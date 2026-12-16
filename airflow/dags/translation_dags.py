'''Tiga DAG translasi data antar-skema berbasis aturan (rule-based SQL), trigger manual:
  1. translation_propose  : susun INSERT ... SELECT dari RULE_SQL + ekspor latest.sql
  2. translation_validate : buat staging FDW + static_check + EXPLAIN + latihan ROLLBACK
  3. translation_apply    : jalankan usulan 'approved' secara atomik per sumber
'''
from __future__ import annotations

import logging
from datetime import datetime

try:
    from airflow.sdk import dag, task
except ImportError:
    from airflow.decorators import dag, task

import metadata_translate as tr

log = logging.getLogger(__name__)

ENABLED = [s for s in tr.SOURCES if s["enabled"]]
_START = datetime(2026, 11, 1)


@dag(
    dag_id="translation_propose",
    schedule=None,
    start_date=_START,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["dataops", "translation", "rules"],
)
def propose():

    @task
    def build_and_save(**context) -> dict:
        rows = tr.build_rule_proposals()
        for r in rows:
            log.info("[%s] %-12s %-8s %s", r["source_system"], r["target_table"], r["status"], (r["error"] or "")[:100])
        tr.save_proposals(context["run_id"], rows)
        path = tr.export_sql_file(context["run_id"], rows)
        summary: dict[str, int] = {}
        for r in rows:
            summary[r["status"]] = summary.get(r["status"], 0) + 1
        log.info("Ringkasan: %s | berkas SQL: %s", summary, path)
        return {"summary": summary, "file": path}

    build_and_save()


propose()


@dag(
    dag_id="translation_validate",
    schedule=None,
    start_date=_START,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["dataops", "translation", "validate"],
)
def validate():

    @task
    def validate_source(source: dict) -> dict:
        ss = source["source_system"]
        n = tr.count_unvalidated(ss)
        if n == 0:
            log.info("%s: tidak ada usulan pending yang perlu divalidasi.", ss)
            return {"source_system": ss, "validated": 0, "failed": 0}
        tr.prepare_staging(source)
        res = tr.validate_pending(ss)
        log.info("%s: %d lolos latihan, %d gagal", ss, res["validated"], res["failed"])
        return res

    validate_source.expand(source=ENABLED)


validate()


@dag(
    dag_id="translation_apply",
    schedule=None,
    start_date=_START,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["dataops", "translation", "apply"],
)
def apply():

    @task
    def apply_source(source_system: str) -> dict:
        res = tr.apply_source(source_system)
        log.info("%s: %d usulan diterapkan %s", source_system, res["applied"], res["detail"])
        return res

    apply_source.expand(source_system=[s["source_system"] for s in ENABLED])


apply()
