import os
import sys
import argparse
import psycopg2

# Tambahkan root directory (dataops_metadata_project/) ke sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import metadata_lib
from adapters.postgres_adapter import PostgresAdapter
from adapters.mysql_adapter import MySQLAdapter

META_DB_URI = os.getenv("META_DB_URI", "postgresql://postgres:postgres@localhost:5432/dest_db")

ADAPTER_MAP = {
    "pg2": {
        "adapter_cls": PostgresAdapter,
        "db_name": os.getenv("PG2_DB_NAME", "source_pg2"),
        "source_system": "postgres_2",
        "conn_uri": os.getenv("PG2_URI", "postgresql://postgres:postgres@localhost:5433/source_pg2"),
    },
    "pg3": {
        "adapter_cls": PostgresAdapter,
        "db_name": os.getenv("PG3_DB_NAME", "source_pg3"),
        "source_system": "postgres_3",
        "conn_uri": os.getenv("PG3_URI", "postgresql://postgres:postgres@localhost:5434/source_pg3"),
    },
    "mysql": {
        "adapter_cls": MySQLAdapter,
        "db_name": os.getenv("MYSQL_DB_NAME", "source_mysql"),
        "source_system": "mysql_1",
        "conn_uri": os.getenv("MYSQL_URI", "mysql://root:root@localhost:3306/source_mysql"),
    },
    "dest": {
        "adapter_cls": PostgresAdapter,
        "db_name": os.getenv("DEST_DB_NAME", "dest_db"),
        "source_system": "postgres_dest",
        "conn_uri": META_DB_URI,
    },
}


def sync_target(target_key: str, schema_name: str, clean_proposals: bool = False):
    if target_key not in ADAPTER_MAP:
        raise ValueError(f"Target '{target_key}' tidak dikenal. Pilih: {list(ADAPTER_MAP.keys())}")

    cfg = ADAPTER_MAP[target_key]
    db_name = cfg["db_name"]
    source_system = cfg["source_system"]

    # Inisialisasi adapter sesuai arsitektur Multi-DBMS
    adapter = cfg["adapter_cls"](conn_uri=cfg["conn_uri"], db_name=db_name)
    tables_metadata = adapter.extract_metadata(schema_name=schema_name)
    active_tables = [t["table_name"] for t in tables_metadata]

    meta_conn = psycopg2.connect(META_DB_URI)
    try:
        with meta_conn.cursor() as cur:
            # 1. Hapus metadata tabel lama (ghost tables) di metadata_store
            if active_tables:
                cur.execute(
                    """
                    DELETE FROM metadata_store.schema_embeddings
                    WHERE db_name = %s AND schema_name = %s AND table_name != ALL(%s)
                    """,
                    (db_name, schema_name, active_tables),
                )
            else:
                cur.execute(
                    "DELETE FROM metadata_store.schema_embeddings WHERE db_name = %s AND schema_name = %s",
                    (db_name, schema_name),
                )

            # 2. Opsional: bersihkan proposal mapping lama jika eksperimen diulang dari nol
            if clean_proposals:
                cur.execute(
                    "DELETE FROM mapping_store.mapping_proposals WHERE source_db = %s AND source_schema = %s",
                    (db_name, schema_name),
                )

            # 3. Bangun dokumen DDL, hitung SHA-256 hash, generate embedding 768d, dan UPSERT
            for table in tables_metadata:
                ddl_doc = metadata_lib.build_ddl_document(table)
                schema_hash = metadata_lib.compute_schema_hash(ddl_doc)
                embedding = metadata_lib.generate_embedding(ddl_doc)

                cur.execute(
                    """
                    INSERT INTO metadata_store.schema_embeddings
                        (db_name, schema_name, table_name, source_system, ddl_document, foreign_key_tables, schema_hash, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (db_name, schema_name, table_name)
                    DO UPDATE SET
                        source_system = EXCLUDED.source_system,
                        ddl_document = EXCLUDED.ddl_document,
                        foreign_key_tables = EXCLUDED.foreign_key_tables,
                        schema_hash = EXCLUDED.schema_hash,
                        embedding = EXCLUDED.embedding,
                        updated_at = NOW()
                    """,
                    (
                        db_name,
                        schema_name,
                        table["table_name"],
                        source_system,
                        ddl_doc,
                        table.get("foreign_key_tables", []),
                        schema_hash,
                        embedding,
                    ),
                )
        meta_conn.commit()
        print(f"[OK] Sinkronisasi {len(tables_metadata)} tabel untuk '{target_key}' ({db_name}.{schema_name}) selesai.")
    finally:
        meta_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CLI Re-indexing Metadata Eksperimen Multi-DBMS")
    parser.add_argument("--target", required=True, choices=["pg2", "pg3", "mysql", "dest", "all"], help="Target DBMS")
    parser.add_argument("--schema", default="public", help="Nama schema/database target (default: public)")
    parser.add_argument("--clean-proposals", action="store_true", help="Hapus proposal lama di mapping_store")
    args = parser.parse_args()

    targets = ["pg2", "pg3", "mysql"] if args.target == "all" else [args.target]
    for t in targets:
        sc = os.getenv("MYSQL_DB_NAME", "source_mysql") if t == "mysql" and args.schema == "public" else args.schema
        sync_target(t, sc, clean_proposals=args.clean_proposals)
