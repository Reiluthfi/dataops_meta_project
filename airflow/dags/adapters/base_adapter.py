'''Interface dasar & normalizer metadata lintas DBMS.'''
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Any


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_TYPE_MAP = {
    "int2": "SMALLINT",
    "smallint": "SMALLINT",
    "int4": "INTEGER",
    "int": "INTEGER",
    "integer": "INTEGER",
    "int8": "BIGINT",
    "bigint": "BIGINT",
    "character varying": "VARCHAR",
    "varchar": "VARCHAR",
    "character": "CHAR",
    "char": "CHAR",
    "text": "TEXT",
    "numeric": "NUMERIC",
    "decimal": "NUMERIC",
    "boolean": "BOOLEAN",
    "tinyint(1)": "BOOLEAN",
    "timestamp with time zone": "TIMESTAMPTZ",
    "timestamp without time zone": "TIMESTAMP",
    "datetime": "TIMESTAMP",
    "date": "DATE",
}


def normalize_data_type(raw_type: str) -> str:
    '''Menyeragamkan nama tipe data PostgreSQL/MySQL agar representasi DDL konsisten.'''
    t = raw_type.strip().lower()
    if t in _TYPE_MAP:
        return _TYPE_MAP[t]
    for prefix, canonical in (
        ("character varying", "VARCHAR"),
        ("varchar", "VARCHAR"),
        ("character", "CHAR"),
        ("char", "CHAR"),
        ("numeric", "NUMERIC"),
        ("decimal", "NUMERIC"),
        ("int(", "INTEGER"),
        ("bigint(", "BIGINT"),
        ("smallint(", "SMALLINT"),
    ):
        if t.startswith(prefix):
            return canonical + t[len(prefix):].upper()
    return raw_type.strip().upper()


def format_canonical_ddl(
    db_name: str,
    dbms_type: str,
    source_system: str,
    schema: str,
    table: str,
    table_comment: str | None,
    cols: list[dict[str, Any]],
    pk_cols: list[str],
    fk_defs: list[str],
    unique_defs: list[str],
) -> str:
    '''Menyusun dokumen DDL kanonik deterministik yang seragam lintas DBMS.'''
    lines = [
        f"Database: {db_name} (dbms: {dbms_type}, source_system: {source_system})",
        f"Table: {schema}.{table}",
    ]
    if table_comment:
        lines.append(f"Description: {table_comment.strip()}")
    lines.append("Columns:")
    for c in cols:
        dtype = normalize_data_type(c["data_type"])
        parts = [f"- {c['column_name']} {dtype}"]
        if c.get("not_null"):
            parts.append("NOT NULL")
        if c.get("default_expr"):
            parts.append(f"DEFAULT {c['default_expr']}")
        if c.get("column_comment"):
            parts.append(f"-- {c['column_comment'].strip()}")
        lines.append(" ".join(parts))
    if pk_cols:
        lines.append("Primary key:")
        lines.append(f"- PRIMARY KEY ({', '.join(pk_cols)})")
    if fk_defs:
        lines.append("Foreign keys:")
        lines.extend(f"- {d}" for d in sorted(fk_defs))
    if unique_defs:
        lines.append("Unique:")
        lines.extend(f"- {d}" for d in sorted(unique_defs))
    return "\n".join(lines)


class BaseMetadataAdapter(ABC):
    '''Kontrak adapter untuk mengekstrak metadata skema secara READ ONLY.'''

    dbms_type: str = "base"

    @abstractmethod
    def extract_tables(
        self, conn_id: str, db_name: str, source_system: str, schemas: list[str]
    ) -> list[dict[str, Any]]:
        '''Mengembalikan daftar dict metadata tabel tanpa menyentuh tabel data mentah.'''
