'''Adapter ekstraksi metadata READ ONLY dari katalog sistem PostgreSQL (pg_catalog).'''
from __future__ import annotations

import contextlib
from typing import Any

from adapters.base_adapter import BaseMetadataAdapter, format_canonical_ddl, sha256_hex

COLUMNS_SQL = '''
SELECT n.nspname                                   AS schema_name,
       c.relname                                   AS table_name,
       obj_description(c.oid, 'pg_class')          AS table_comment,
       a.attname                                   AS column_name,
       format_type(a.atttypid, a.atttypmod)        AS data_type,
       a.attnotnull                                AS not_null,
       pg_get_expr(d.adbin, d.adrelid)             AS default_expr,
       col_description(c.oid, a.attnum)            AS column_comment
FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
WHERE c.relkind IN ('r', 'p')
  AND n.nspname = ANY(%s)
ORDER BY n.nspname, c.relname, a.attnum
'''

CONSTRAINTS_SQL = '''
SELECT n.nspname                              AS schema_name,
       c.relname                              AS table_name,
       con.contype::text                      AS contype,
       pg_get_constraintdef(con.oid, true)    AS definition,
       rn.nspname                             AS ref_schema,
       rc.relname                             AS ref_table
FROM pg_catalog.pg_constraint con
JOIN pg_catalog.pg_class c      ON c.oid = con.conrelid
JOIN pg_catalog.pg_namespace n  ON n.oid = c.relnamespace
LEFT JOIN pg_catalog.pg_class rc      ON rc.oid = con.confrelid
LEFT JOIN pg_catalog.pg_namespace rn  ON rn.oid = rc.relnamespace
WHERE con.contype IN ('p', 'f', 'u')
  AND c.relkind IN ('r', 'p')
  AND n.nspname = ANY(%s)
ORDER BY n.nspname, c.relname, con.conname
'''


def _is_psycopg3(conn) -> bool:
    return type(conn).__module__.split(".")[0] == "psycopg"


def _set_readonly(conn) -> None:
    if _is_psycopg3(conn):
        conn.read_only = True
    else:
        conn.set_session(readonly=True)


def _dict_cursor(conn):
    if _is_psycopg3(conn):
        from psycopg.rows import dict_row
        return conn.cursor(row_factory=dict_row)
    import psycopg2.extras
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


class PostgresMetadataAdapter(BaseMetadataAdapter):
    dbms_type = "postgresql"

    def extract_tables(
        self, conn_id: str, db_name: str, source_system: str, schemas: list[str]
    ) -> list[dict[str, Any]]:
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        with contextlib.closing(PostgresHook(postgres_conn_id=conn_id).get_conn()) as conn:
            _set_readonly(conn)
            with _dict_cursor(conn) as cur:
                cur.execute("SET search_path = pg_catalog")
                cur.execute(COLUMNS_SQL, (list(schemas),))
                columns = cur.fetchall()
                cur.execute(CONSTRAINTS_SQL, (list(schemas),))
                constraints = cur.fetchall()
            conn.rollback()

        cols_by_tbl: dict[tuple[str, str], list[dict]] = {}
        for r in columns:
            cols_by_tbl.setdefault((r["schema_name"], r["table_name"]), []).append(r)

        cons_by_tbl: dict[tuple[str, str], list[dict]] = {}
        for r in constraints:
            cons_by_tbl.setdefault((r["schema_name"], r["table_name"]), []).append(r)

        tables: list[dict[str, Any]] = []
        for (schema, table), cols in cols_by_tbl.items():
            cons = cons_by_tbl.get((schema, table), [])
            pk_cols = [
                k["definition"].replace("PRIMARY KEY (", "").rstrip(")")
                for k in cons if k["contype"] == "p"
            ]
            fk_defs = [k["definition"] for k in cons if k["contype"] == "f"]
            unique_defs = [k["definition"] for k in cons if k["contype"] == "u"]

            doc = format_canonical_ddl(
                db_name=db_name,
                dbms_type=self.dbms_type,
                source_system=source_system,
                schema=schema,
                table=table,
                table_comment=cols[0]["table_comment"],
                cols=cols,
                pk_cols=pk_cols,
                fk_defs=fk_defs,
                unique_defs=unique_defs,
            )
            fk_tables = sorted({
                f"{k['ref_schema']}.{k['ref_table']}"
                for k in cons
                if k["contype"] == "f" and (k["ref_schema"], k["ref_table"]) != (schema, table)
            })
            tables.append({
                "db_name": db_name,
                "dbms_type": self.dbms_type,
                "source_system": source_system,
                "schema_name": schema,
                "table_name": table,
                "ddl_document": doc,
                "schema_hash": sha256_hex(doc),
                "fk_tables": fk_tables,
            })
        return tables
