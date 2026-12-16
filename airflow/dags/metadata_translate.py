'''Modul translasi data antar-skema berbasis aturan deterministik (RULE_SQL).
Tanpa LLM/Ollama: murni pemetaan SQL tervalidasi + rehearsal ROLLBACK + human approval.
'''
from __future__ import annotations

import logging
import os
import re
from typing import Any

import metadata_lib as lib

log = logging.getLogger(__name__)

DEST_DB = "app_one"
LOADER_ROLE = "meta_loader"
_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")

TARGETS = [
    {"table": "suppliers",   "idempotency": "on_conflict"},
    {"table": "customers",   "idempotency": "on_conflict"},
    {"table": "products",    "idempotency": "on_conflict"},
    {"table": "orders",      "idempotency": "on_conflict"},
    {"table": "order_items", "idempotency": "not_exists"},
    {"table": "reviews",     "idempotency": "not_exists"},
]
TARGET_SEQ = {t["table"]: i for i, t in enumerate(TARGETS)}
TARGET_BY_TABLE = {t["table"]: t for t in TARGETS}

SOURCES = [
    {"conn_id": "pg2", "dbms_type": "postgresql", "db_name": "app_two",   "source_system": "pg2", "enabled": True},
    {"conn_id": "pg3", "dbms_type": "postgresql", "db_name": "app_three", "source_system": "pg3", "enabled": True},
]

_PG2_STATUS = (
    "CASE lower(btrim(o.status)) WHEN 'selesai' THEN 'completed' WHEN 'dikirim' THEN 'shipped' "
    "WHEN 'batal' THEN 'cancelled' WHEN 'pending' THEN 'pending' ELSE lower(btrim(o.status)) END"
)
_PG3_STATUS = (
    "CASE o.status WHEN 0 THEN 'pending' WHEN 1 THEN 'paid' WHEN 2 THEN 'shipped' "
    "WHEN 3 THEN 'completed' WHEN 9 THEN 'cancelled' ELSE 'unknown' END"
)

RULE_SKIP = {
    ("pg2", "reviews"): "NOT_APPLICABLE: sumber pg2 tidak punya tabel reviews",
    ("pg3", "suppliers"): "NOT_APPLICABLE: sumber pg3 tidak punya tabel suppliers",
}

# Kamus aturan SQL deterministik per pasangan (source_system, target_table)
RULE_SQL = {
    # ----------------------------- pg2 (app_two): konvensi Indonesia, IDR -----------------------------
    ("pg2", "suppliers"): '''INSERT INTO public.suppliers (name, contact, city, source_system, source_id)
SELECT s.nama, NULLIF(btrim(s.kontak), ''), s.kota, 'pg2', s.id::text
FROM staging_pg2.suppliers s
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg2", "customers"): '''INSERT INTO public.customers (full_name, email, phone, city, country, created_at, source_system, source_id)
SELECT btrim(c.nama), NULLIF(lower(btrim(c.email)), ''), NULLIF(btrim(c.telepon), ''), c.kota, 'ID',
       COALESCE(c.created_at::timestamptz, now()), 'pg2', c.id::text
FROM staging_pg2.customers c
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg2", "products"): '''INSERT INTO public.products (sku, name, category, price, currency, stock, supplier_id, source_system, source_id)
SELECT p.kode, p.nama, p.kategori, p.harga, 'IDR', COALESCE(p.stok, 0), s.id, 'pg2', p.id::text
FROM staging_pg2.products p
LEFT JOIN public.suppliers s ON s.source_system = 'pg2' AND s.source_id = p.supplier_id::text
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg2", "orders"): f'''INSERT INTO public.orders (customer_id, ordered_at, status, total_amount, currency, source_system, source_id)
SELECT c.id, o.tanggal::timestamptz, {_PG2_STATUS}, COALESCE(o.total, 0), 'IDR', 'pg2', o.id::text
FROM staging_pg2.orders o
JOIN public.customers c ON c.source_system = 'pg2' AND c.source_id = o.customer_id::text
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg2", "order_items"): '''INSERT INTO public.order_items (order_id, product_id, qty, unit_price)
SELECT o.id, p.id, i.qty, i.harga
FROM staging_pg2.order_items i
JOIN public.orders o ON o.source_system = 'pg2' AND o.source_id = i.order_id::text
JOIN public.products p ON p.source_system = 'pg2' AND p.source_id = i.product_id::text
WHERE NOT EXISTS (SELECT 1 FROM public.order_items x
                  WHERE x.order_id = o.id AND x.product_id = p.id AND x.qty = i.qty AND x.unit_price = i.harga)''',
    # ----------------------------- pg3 (app_three): konvensi Inggris, USD -----------------------------
    ("pg3", "customers"): '''INSERT INTO public.customers (full_name, email, phone, city, country, birth_date, is_vip, source_system, source_id)
SELECT btrim(c.first_name || ' ' || COALESCE(c.last_name, '')), NULLIF(lower(btrim(c.email)), ''),
       NULLIF(btrim(c.phone), ''), c.city, c.country_code, c.birth_date, COALESCE(c.is_vip, false), 'pg3', c.customer_id
FROM staging_pg3.customers c
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg3", "products"): '''INSERT INTO public.products (sku, name, category, price, currency, stock, is_active, supplier_id, source_system, source_id)
SELECT p.sku, p.title, p.category, p.price_usd, 'USD', COALESCE(p.qty_on_hand, 0), COALESCE(p.active, true),
       NULL::bigint, 'pg3', p.product_id::text
FROM staging_pg3.products p
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg3", "orders"): f'''INSERT INTO public.orders (customer_id, ordered_at, status, total_amount, currency, source_system, source_id)
SELECT c.id, o.ordered_at, {_PG3_STATUS}, COALESCE(o.total_usd, 0), 'USD', 'pg3', o.order_id::text
FROM staging_pg3.orders o
JOIN public.customers c ON c.source_system = 'pg3' AND c.source_id = o.customer_id
ON CONFLICT (source_system, source_id) DO NOTHING''',
    ("pg3", "order_items"): '''INSERT INTO public.order_items (order_id, product_id, qty, unit_price)
SELECT o.id, p.id, l.quantity, l.unit_price_usd
FROM staging_pg3.order_lines l
JOIN public.orders o ON o.source_system = 'pg3' AND o.source_id = l.order_id::text
JOIN public.products p ON p.source_system = 'pg3' AND p.source_id = l.product_id::text
WHERE NOT EXISTS (SELECT 1 FROM public.order_items x
                  WHERE x.order_id = o.id AND x.product_id = p.id AND x.qty = l.quantity AND x.unit_price = l.unit_price_usd)''',
    ("pg3", "reviews"): '''INSERT INTO public.reviews (product_id, customer_id, rating, comment, created_at, source_system, source_id)
SELECT p.id, c.id, r.rating, r.comment, r.created_at, 'pg3', r.review_id::text
FROM staging_pg3.reviews r
JOIN public.products p ON p.source_system = 'pg3' AND p.source_id = r.product_id::text
JOIN public.customers c ON c.source_system = 'pg3' AND c.source_id = r.customer_id
WHERE NOT EXISTS (SELECT 1 FROM public.reviews x WHERE x.source_system = 'pg3' AND x.source_id = r.review_id::text)''',
}


def _lit(v: Any) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def _short(exc: Exception) -> str:
    return " ".join(str(exc).strip().splitlines()[:3])[:500]


def _ident(name: str) -> str:
    if not _IDENT.match(name):
        raise ValueError(f"Identifier tidak valid: {name!r}")
    return name


def _guard(cur, timeout: str = "60s") -> None:
    cur.execute(f"SET LOCAL ROLE {LOADER_ROLE}")
    cur.execute("SET LOCAL search_path = pg_catalog")
    cur.execute(f"SET LOCAL statement_timeout = '{timeout}'")


def prepare_staging(source: dict) -> str:
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    ss = _ident(source["source_system"])
    stg, srv = f"staging_{ss}", f"srv_{ss}"
    c = PostgresHook.get_connection(source["conn_id"])
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS postgres_fdw WITH SCHEMA metadata_store")
            cur.execute(f"DROP SCHEMA IF EXISTS {stg} CASCADE")
            cur.execute(f"DROP SERVER IF EXISTS {srv} CASCADE")
            cur.execute(
                f"CREATE SERVER {srv} FOREIGN DATA WRAPPER postgres_fdw OPTIONS "
                f"(host {_lit(c.host)}, port {_lit(c.port or 5432)}, dbname {_lit(source['db_name'])})"
            )
            opts = f"OPTIONS (user {_lit(c.login)}, password {_lit(c.password)})"
            cur.execute(f"CREATE USER MAPPING FOR CURRENT_USER SERVER {srv} {opts}")
            cur.execute(f"CREATE USER MAPPING FOR {LOADER_ROLE} SERVER {srv} {opts}")
            cur.execute(f"CREATE SCHEMA {stg}")
            cur.execute(f"IMPORT FOREIGN SCHEMA public FROM SERVER {srv} INTO {stg}")
            cur.execute(f"GRANT USAGE ON SCHEMA {stg} TO {LOADER_ROLE}")
            cur.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {stg} TO {LOADER_ROLE}")
            cur.execute(f"GRANT USAGE ON SCHEMA public TO {LOADER_ROLE}")
            cur.execute(f"GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO {LOADER_ROLE}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    log.info("Staging %s siap (server %s)", stg, srv)
    return stg


_FORBIDDEN = re.compile(
    r"\b(drop|alter|truncate|grant|revoke|copy|create|delete|update|call|execute|"
    r"pg_sleep|pg_read_file|lo_import)\b", re.I,
)


def static_check(sql: str, source: dict, target: dict) -> str | None:
    s = sql.strip().rstrip(";").strip()
    t = target["table"]
    if not re.match(rf"(?is)^insert\s+into\s+public\.{t}\s*\(", s):
        return f"Harus diawali 'INSERT INTO public.{t} (kolom, ...)'."
    if ";" in s:
        return "Hanya boleh satu statement."
    if "--" in s or "/*" in s:
        return "Jangan sertakan komentar SQL."
    bad = _FORBIDDEN.search(s)
    if bad:
        return f"Kata terlarang: {bad.group(0)!r}."
    if not re.search(r"(?is)\bselect\b", s):
        return "Harus berbentuk INSERT ... SELECT."
    if f"'{source['source_system']}'" not in s:
        return f"Kolom source_system harus diisi literal '{source['source_system']}'."
    if target["idempotency"] == "on_conflict":
        if not re.search(r"(?is)on\s+conflict\s*(\([^)]*\))?\s*do\s+nothing", s):
            return "Harus diakhiri ON CONFLICT (source_system, source_id) DO NOTHING."
    elif not re.search(r"(?is)\bnot\s+exists\b", s):
        return "Harus memakai WHERE NOT EXISTS agar idempoten."
    return None


def explain_check(sql: str) -> str | None:
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            _guard(cur)
            try:
                cur.execute("EXPLAIN " + sql.strip().rstrip(";"))
            except Exception as exc:  # noqa: BLE001
                return _short(exc)
        return None
    finally:
        conn.rollback()
        conn.close()


def propose_from_rules(source: dict, target: dict) -> dict:
    key = (source["source_system"], target["table"])
    if key in RULE_SKIP:
        return {"status": "skipped", "sql": None, "error": RULE_SKIP[key]}
    sql = RULE_SQL.get(key)
    if not sql:
        return {"status": "failed", "sql": None,
                "error": f"Tidak ada aturan untuk {key[0]}.{key[1]}."}
    err = static_check(sql, source, target)
    if err:
        return {"status": "failed", "sql": sql, "error": err}
    return {"status": "ok", "sql": sql.strip().rstrip(";"), "error": None}


def build_rule_proposals(sources: list[dict] | None = None) -> list[dict]:
    rows = []
    for src in sources if sources is not None else [x for x in SOURCES if x["enabled"]]:
        for tgt in TARGETS:
            r = propose_from_rules(src, tgt)
            rows.append({
                "source_system": src["source_system"],
                "target_table": tgt["table"],
                "seq": TARGET_SEQ[tgt["table"]],
                "sql": r["sql"],
                "status": {"ok": "pending", "skipped": "skipped"}.get(r["status"], "failed"),
                "rehearsal_rows": None,
                "error": r["error"],
                "rule_source": "rules",
            })
    return rows


OUT_DIR = os.getenv("TRANSLATION_OUT_DIR", "/opt/airflow/plugins/translation_out")


def export_sql_file(batch_id: str, rows: list[dict], out_dir: str | None = None) -> str | None:
    out_dir = out_dir or OUT_DIR
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", batch_id)
    lines = [
        f"-- Usulan SQL translasi berbasis aturan (rule-based). batch = {batch_id}",
        "",
    ]
    for r in sorted(rows, key=lambda x: (x["source_system"], x["seq"])):
        lines.append(f"-- [{r['source_system']}] urutan {r['seq']} -> public.{r['target_table']} status={r['status']}")
        if r["sql"]:
            lines.append(r["sql"].rstrip().rstrip(";") + ";")
        elif r["error"]:
            lines.append("-- " + str(r["error"]).replace("\n", " "))
        lines.append("")
    text = "\n".join(lines)
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"proposals_{safe}.sql")
        for name in (path, os.path.join(out_dir, "latest.sql")):
            with open(name, "w", encoding="utf-8") as f:
                f.write(text)
        return path
    except OSError as exc:
        log.warning("Gagal menulis berkas ekspor di %s: %s", out_dir, exc)
        return None


def rehearse(items: list[dict]) -> dict[str, tuple[int | None, str | None]]:
    conn = lib.get_store_conn()
    out: dict[str, tuple[int | None, str | None]] = {}
    try:
        with conn.cursor() as cur:
            _guard(cur, "120s")
            for it in items:
                cur.execute("SAVEPOINT rh")
                try:
                    cur.execute(it["sql"])
                    out[it["target_table"]] = (cur.rowcount, None)
                    cur.execute("RELEASE SAVEPOINT rh")
                except Exception as exc:  # noqa: BLE001
                    cur.execute("ROLLBACK TO SAVEPOINT rh")
                    out[it["target_table"]] = (None, _short(exc))
    finally:
        conn.rollback()
        conn.close()
    return out


SUPERSEDE_SQL = (
    "UPDATE metadata_store.mapping_proposals SET status = 'superseded' "
    "WHERE source_system = %s AND target_table = %s "
    "AND status IN ('pending','approved','failed','skipped')"
)
INSERT_SQL = (
    "INSERT INTO metadata_store.mapping_proposals "
    "(batch_id, source_system, target_table, seq, sql_text, status, rehearsal_rows, error, rule_source) "
    "VALUES (%(batch_id)s, %(source_system)s, %(target_table)s, %(seq)s, %(sql)s, %(status)s, "
    "%(rehearsal_rows)s, %(error)s, %(rule_source)s)"
)


def save_proposals(batch_id: str, rows: list[dict]) -> None:
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            for r in rows:
                cur.execute(SUPERSEDE_SQL, (r["source_system"], r["target_table"]))
                cur.execute(INSERT_SQL, {**r, "batch_id": batch_id})
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def count_unvalidated(source_system: str) -> int:
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM metadata_store.mapping_proposals "
                "WHERE source_system = %s AND status = 'pending' AND rehearsal_rows IS NULL AND sql_text IS NOT NULL",
                (source_system,),
            )
            return int(cur.fetchone()[0])
    finally:
        conn.close()


def validate_pending(source_system: str) -> dict:
    src = next((x for x in SOURCES if x["source_system"] == source_system), None)
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, target_table, sql_text FROM metadata_store.mapping_proposals "
                "WHERE source_system = %s AND status = 'pending' AND rehearsal_rows IS NULL "
                "AND sql_text IS NOT NULL ORDER BY seq, id",
                (source_system,),
            )
            rows = cur.fetchall()
        conn.rollback()
    finally:
        conn.close()

    failed: dict[int, str] = {}
    ok: list[tuple[int, str, str]] = []
    for pid, table, sql in rows:
        tgt = TARGET_BY_TABLE.get(table)
        if src is None or tgt is None:
            failed[pid] = f"Sumber {source_system!r} atau target {table!r} tidak dikenal."
            continue
        err = static_check(sql, src, tgt) or explain_check(sql)
        if err:
            failed[pid] = err
        else:
            ok.append((pid, table, sql))

    rehearsal = rehearse([{"target_table": t, "sql": q} for _p, t, q in ok]) if ok else {}
    results: dict[int, int] = {}
    for pid, table, _q in ok:
        n, err = rehearsal.get(table, (None, "tidak ikut latihan"))
        if err:
            failed[pid] = err
        else:
            results[pid] = n

    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            for pid, n in results.items():
                cur.execute(
                    "UPDATE metadata_store.mapping_proposals SET rehearsal_rows = %s, error = NULL WHERE id = %s",
                    (n, pid),
                )
            for pid, err in failed.items():
                cur.execute(
                    "UPDATE metadata_store.mapping_proposals SET status = 'failed', error = %s WHERE id = %s",
                    (err, pid),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "source_system": source_system,
        "validated": len(results),
        "failed": len(failed),
        "rows": {str(k): v for k, v in results.items()},
    }


def apply_source(source_system: str) -> dict:
    conn = lib.get_store_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, target_table, sql_text, rehearsal_rows FROM metadata_store.mapping_proposals "
                "WHERE source_system = %s AND status = 'approved' ORDER BY seq, id",
                (source_system,),
            )
            rows = cur.fetchall()
            if not rows:
                conn.rollback()
                return {"source_system": source_system, "applied": 0, "detail": []}
            unvalidated = [r[0] for r in rows if r[3] is None]
            if unvalidated:
                conn.rollback()
                raise ValueError(
                    f"Usulan id={unvalidated} berstatus approved tapi belum divalidasi."
                )
            _guard(cur, "300s")
            done: list[tuple[int, str, int]] = []
            try:
                for pid, table, sql, _rh in rows:
                    cur.execute(sql)
                    done.append((pid, table, cur.rowcount))
                cur.execute("RESET ROLE")
                for pid, _t, n in done:
                    cur.execute(
                        "UPDATE metadata_store.mapping_proposals "
                        "SET status = 'applied', applied_rows = %s, applied_at = now() WHERE id = %s",
                        (n, pid),
                    )
                conn.commit()
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                failing = rows[len(done)][0] if len(done) < len(rows) else None
                if failing is not None:
                    with conn.cursor() as c2:
                        c2.execute(
                            "UPDATE metadata_store.mapping_proposals SET status = 'failed', error = %s WHERE id = %s",
                            (_short(exc), failing),
                        )
                    conn.commit()
                raise
        return {
            "source_system": source_system,
            "applied": len(done),
            "detail": [{"table": t, "rows": n} for _p, t, n in done],
        }
    finally:
        conn.close()
