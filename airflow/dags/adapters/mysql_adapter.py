'''Adapter ekstraksi metadata READ ONLY dari information_schema MySQL/MariaDB.'''
from __future__ import annotations

import contextlib
from typing import Any

from adapters.base_adapter import BaseMetadataAdapter, format_canonical_ddl, sha256_hex

TABLES_SQL = '''
SELECT TABLE_SCHEMA AS schema_name,
       TABLE_NAME   AS table_name,
       TABLE_COMMENT AS table_comment
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = %s
  AND TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME
'''

COLUMNS_SQL = '''
SELECT TABLE_SCHEMA   AS schema_name,
       TABLE_NAME     AS table_name,
       COLUMN_NAME    AS column_name,
       COLUMN_TYPE    AS data_type,
       (IS_NULLABLE = 'NO') AS not_null,
       COLUMN_DEFAULT AS default_expr,
       COLUMN_COMMENT AS column_comment,
       COLUMN_KEY     AS column_key
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = %s
ORDER BY TABLE_NAME, ORDINAL_POSITION
'''

FK_SQL = '''
SELECT TABLE_SCHEMA            AS schema_name,
       TABLE_NAME              AS table_name,
       COLUMN_NAME             AS column_name,
       REFERENCED_TABLE_SCHEMA AS ref_schema,
       REFERENCED_TABLE_NAME   AS ref_table,
       REFERENCED_COLUMN_NAME  AS ref_column
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = %s
  AND REFERENCED_TABLE_NAME IS NOT NULL
ORDER BY TABLE_NAME, ORDINAL_POSITION
'''


class MySQLMetadataAdapter(BaseMetadataAdapter):
    dbms_type = "mysql"

    def extract_tables(
        self, conn_id: str, db_name: str, source_system: str, schemas: list[str]
    ) -> list[dict[str, Any]]:
        from airflow.hooks.base import BaseHook

        c = BaseHook.get_connection(conn_id)
        try:
            import pymysql
            conn = pymysql.connect(
                host=c.host,
                port=int(c.port or 3306),
                user=c.login,
                password=c.password,
                database=db_name,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
        except ImportError:
            import mysql.connector
            conn = mysql.connector.connect(
                host=c.host,
                port=int(c.port or 3306),
                user=c.login,
                password=c.password,
                database=db_name,
            )

        tables: list[dict[str, Any]] = []
        with contextlib.closing(conn):
            cur = conn.cursor(dictionary=True) if not hasattr(conn, "cursorclass") else conn.cursor()
            with contextlib.closing(cur):
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                for target_schema in schemas:
                    cur.execute(TABLES_SQL, (target_schema,))
                    tbl_rows = cur.fetchall()
                    cur.execute(COLUMNS_SQL, (target_schema,))
                    col_rows = cur.fetchall()
                    cur.execute(FK_SQL, (target_schema,))
                    fk_rows = cur.fetchall()

                    comments_by_tbl = {r["table_name"]: r["table_comment"] for r in tbl_rows}
                    cols_by_tbl: dict[str, list[dict]] = {}
                    for r in col_rows:
                        cols_by_tbl.setdefault(r["table_name"], []).append(r)

                    fks_by_tbl: dict[str, list[dict]] = {}
                    for r in fk_rows:
                        fks_by_tbl.setdefault(r["table_name"], []).append(r)

                    for tbl, cols in cols_by_tbl.items():
                        pk_cols = [col["column_name"] for col in cols if col.get("column_key") == "PRI"]
                        unique_defs = [
                            f"UNIQUE ({col['column_name']})"
                            for col in cols if col.get("column_key") == "UNI"
                        ]
                        t_fks = fks_by_tbl.get(tbl, [])
                        fk_defs = [
                            f"FOREIGN KEY ({f['column_name']}) REFERENCES {f['ref_schema']}.{f['ref_table']}({f['ref_column']})"
                            for f in t_fks
                        ]
                        fk_tables = sorted({
                            f"{f['ref_schema']}.{f['ref_table']}"
                            for f in t_fks
                            if (f["ref_schema"], f["ref_table"]) != (target_schema, tbl)
                        })
                        doc = format_canonical_ddl(
                            db_name=db_name,
                            dbms_type=self.dbms_type,
                            source_system=source_system,
                            schema=target_schema,
                            table=tbl,
                            table_comment=comments_by_tbl.get(tbl),
                            cols=cols,
                            pk_cols=pk_cols,
                            fk_defs=fk_defs,
                            unique_defs=unique_defs,
                        )
                        tables.append({
                            "db_name": db_name,
                            "dbms_type": self.dbms_type,
                            "source_system": source_system,
                            "schema_name": target_schema,
                            "table_name": tbl,
                            "ddl_document": doc,
                            "schema_hash": sha256_hex(doc),
                            "fk_tables": fk_tables,
                        })
            conn.rollback()
        return tables
