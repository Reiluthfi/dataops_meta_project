'''DAG: sinkronisasi metadata Multi-DBMS -> metadata_store.schema_embeddings (pgvector).

Alur per sumber database (dynamic task mapping):
  1. extract_and_diff : panggil adapter sesuai dbms_type (READ ONLY) -> SHA-256 -> deteksi drift
  2. embed_and_upsert : hitung embedding HANYA untuk tabel baru/berubah -> UPSERT/DELETE atomik
'''
from __future__ import annotations

import contextlib
import logging
from datetime import datetime, timedelta

try:
    from airflow.sdk import dag, task
except ImportError:
    from airflow.decorators import dag, task

import metadata_lib as lib
from adapters import get_adapter

log = logging.getLogger(__name__)

# Daftar sumber Multi-DBMS (PostgreSQL & MySQL)
SOURCES = [
    {"conn_id": "pg1",       "dbms_type": "postgresql", "db_name": "app_one",   "source_system": "pg1",       "schemas": ["public"],   "enabled": True},
    {"conn_id": "pg2",       "dbms_type": "postgresql", "db_name": "app_two",   "source_system": "pg2",       "schemas": ["public"],   "enabled": True},
    {"conn_id": "pg3",       "dbms_type": "postgresql", "db_name": "app_three", "source_system": "pg3",       "schemas": ["public"],   "enabled": True},
    {"conn_id": "mysql_src", "dbms_type": "mysql",      "db_name": "app_four",  "source_system": "mysql_src", "schemas": ["app_four"], "enabled": True},
]
ENABLED_SOURCES = [s for s in SOURCES if s["enabled"]]


@dag(
    dag_id="metadata_sync_dag",
    schedule="*/30 * * * *",
    start_date=datetime(2026, 11, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
    tags=["dataops", "metadata", "pgvector", "multi-dbms"],
)
def metadata_sync_dag():

    @task
    def extract_and_diff(source: dict) -> dict:
        adapter = get_adapter(source["dbms_type"])
        extracted = adapter.extract_tables(
            conn_id=source["conn_id"],
            db_name=source["db_name"],
            source_system=source["source_system"],
            schemas=source["schemas"],
        )

        with contextlib.closing(lib.get_store_conn()) as store:
            existing = lib.load_store_hashes(store, source["db_name"])

        upserts, deletes = lib.plan_drift(extracted, existing, source["schemas"])
        log.info(
            "[%s:%s] %d tabel di sumber, %d baru/berubah, %d dihapus, %d tidak berubah",
            source["dbms_type"], source["db_name"], len(extracted),
            len(upserts), len(deletes), len(extracted) - len(upserts),
        )
        return {"db_name": source["db_name"], "upserts": upserts, "deletes": deletes}

    @task
    def embed_and_upsert(plan: dict) -> dict:
        upserts, deletes = plan["upserts"], plan["deletes"]
        if not upserts and not deletes:
            log.info("%s: tidak ada perubahan skema, skip embedding.", plan["db_name"])
            return {"db_name": plan["db_name"], "upserted": 0, "deleted": 0}

        rows = []
        if upserts:
            vectors = lib.embed_documents([t["ddl_document"] for t in upserts])
            for t, v in zip(upserts, vectors):
                rows.append({**t, "embedding": lib.to_pgvector(v)})

        with contextlib.closing(lib.get_store_conn()) as store:
            lib.apply_changes(store, plan["db_name"], rows, deletes)

        log.info("%s: upsert %d, delete %d", plan["db_name"], len(rows), len(deletes))
        return {"db_name": plan["db_name"], "upserted": len(rows), "deleted": len(deletes)}

    plans = extract_and_diff.expand(source=ENABLED_SOURCES)
    embed_and_upsert.expand(plan=plans)


metadata_sync_dag()
