'''Core library untuk orkestrasi metadata DataOps:
- Embedding lokal deterministik (768 dimensi, tanpa Ollama/LLM eksternal)
- Deteksi schema drift (SHA-256) & sinkronisasi inkremental ke pgvector
- Semantic retrieval top-K + ekspansi relasi Foreign Key
'''
from __future__ import annotations

import hashlib
import logging
import os
import struct
from typing import Any

log = logging.getLogger(__name__)

EMBED_DIM = 768
EMBED_PROVIDER = os.getenv("EMBED_PROVIDER", "local")  # local | sentence-transformers
ST_MODEL = os.getenv("ST_MODEL", "paraphrase-multilingual-mpnet-base-v2")
STORE_CONN_ID = os.getenv("STORE_CONN_ID", "pg1")

_st_model = None


def _is_psycopg3(conn) -> bool:
    return type(conn).__module__.split(".")[0] == "psycopg"


def _dict_cursor(conn):
    if _is_psycopg3(conn):
        from psycopg.rows import dict_row
        return conn.cursor(row_factory=dict_row)
    import psycopg2.extras
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


def _connect_dsn(dsn: str):
    try:
        import psycopg
        return psycopg.connect(dsn)
    except ImportError:
        import psycopg2
        return psycopg2.connect(dsn)


# ==========================================================================
# 1. EMBEDDING LOKAL (768 DIMENSI, TANPA OLLAMA)
# ==========================================================================
def _deterministic_hash_embed(text: str, dim: int = EMBED_DIM) -> list[float]:
    '''Fallback embedding lokal ringan (768d) berbasis token hashing.'''
    vec = [0.0] * dim
    tokens = text.lower().split()
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        for i in range(0, len(digest), 4):
            val = struct.unpack(">I", digest[i : i + 4])[0]
            idx = val % dim
            sign = 1.0 if (val & 1) else -1.0
            vec[idx] += sign
    norm = sum(x * x for x in vec) ** 0.5
    if norm > 0:
        vec = [x / norm for x in vec]
    return vec


def _st_embed(texts: list[str]) -> list[list[float]]:
    global _st_model
    if _st_model is None:
        from sentence_transformers import SentenceTransformer
        _st_model = SentenceTransformer(ST_MODEL)
    return _st_model.encode(texts, normalize_embeddings=True).tolist()


def embed_documents(texts: list[str]) -> list[list[float]]:
    if EMBED_PROVIDER == "sentence-transformers":
        try:
            vecs = _st_embed(texts)
            if all(len(v) == EMBED_DIM for v in vecs):
                return vecs
        except ImportError:
            log.warning("sentence-transformers tidak tersedia; memakai local hash embedding 768d.")
    return [_deterministic_hash_embed(t, EMBED_DIM) for t in texts]


def embed_query(text: str) -> list[float]:
    return embed_documents([text])[0]


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"


# ==========================================================================
# 2. METADATA STORE: DRIFT CHECK + UPSERT + DELETE
# ==========================================================================
def get_store_conn():
    dsn = os.getenv("STORE_DSN")
    if dsn:
        conn = _connect_dsn(dsn)
    else:
        from airflow.providers.postgres.hooks.postgres import PostgresHook
        conn = PostgresHook(postgres_conn_id=STORE_CONN_ID).get_conn()
    with conn.cursor() as cur:
        cur.execute("SET search_path = metadata_store, public")
    conn.commit()
    return conn


def load_store_hashes(conn, db_name: str) -> dict[tuple[str, str], str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT schema_name, table_name, schema_hash "
            "FROM metadata_store.schema_embeddings WHERE db_name = %s",
            (db_name,),
        )
        return {(s, t): h.strip() for s, t, h in cur.fetchall()}


def plan_drift(extracted: list[dict], existing: dict[tuple[str, str], str], schemas: list[str]):
    current = {(t["schema_name"], t["table_name"]): t for t in extracted}
    upserts = [t for k, t in current.items() if existing.get(k) != t["schema_hash"]]
    deletes = [list(k) for k in existing if k[0] in schemas and k not in current]
    return upserts, deletes


UPSERT_SQL = '''
INSERT INTO metadata_store.schema_embeddings
    (db_name, dbms_type, schema_name, table_name, source_system, schema_hash,
     ddl_document, fk_tables, embedding, updated_at)
VALUES
    (%(db_name)s, %(dbms_type)s, %(schema_name)s, %(table_name)s, %(source_system)s, %(schema_hash)s,
     %(ddl_document)s, %(fk_tables)s, %(embedding)s::vector, now())
ON CONFLICT (db_name, schema_name, table_name) DO UPDATE SET
    dbms_type     = EXCLUDED.dbms_type,
    source_system = EXCLUDED.source_system,
    schema_hash   = EXCLUDED.schema_hash,
    ddl_document  = EXCLUDED.ddl_document,
    fk_tables     = EXCLUDED.fk_tables,
    embedding     = EXCLUDED.embedding,
    updated_at    = now()
'''


def apply_changes(conn, db_name: str, rows: list[dict], deletes: list[list[str]]) -> None:
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(UPSERT_SQL, row)
        for schema, table in deletes:
            cur.execute(
                "DELETE FROM metadata_store.schema_embeddings "
                "WHERE db_name = %s AND schema_name = %s AND table_name = %s",
                (db_name, schema, table),
            )
    conn.commit()


# ==========================================================================
# 3. SEMANTIC RETRIEVAL + FK EXPANSION
# ==========================================================================
SEARCH_SQL = '''
SELECT db_name, dbms_type, schema_name, table_name, source_system, ddl_document, fk_tables,
       1 - (embedding <=> %(q)s::vector) AS similarity
FROM metadata_store.schema_embeddings
WHERE (%(db_name)s::text IS NULL OR db_name = %(db_name)s)
ORDER BY embedding <=> %(q)s::vector
LIMIT %(k)s
'''

FETCH_RELATED_SQL = '''
SELECT db_name, dbms_type, schema_name, table_name, source_system, ddl_document, fk_tables,
       NULL::float AS similarity
FROM metadata_store.schema_embeddings
WHERE db_name = %s AND (schema_name || '.' || table_name) = ANY(%s)
'''


def _expand_related(cur, hits: list[dict], depth: int, max_extra: int) -> list[dict]:
    seen = {(h["db_name"], h["schema_name"], h["table_name"]) for h in hits}
    extras: list[dict] = []
    frontier = hits
    for _ in range(depth):
        wanted: dict[str, set[str]] = {}
        for h in frontier:
            for ref in h["fk_tables"] or []:
                schema, table = ref.split(".", 1)
                if (h["db_name"], schema, table) not in seen:
                    wanted.setdefault(h["db_name"], set()).add(ref)
        new_rows: list[dict] = []
        for db, refs in wanted.items():
            cur.execute(FETCH_RELATED_SQL, (db, sorted(refs)))
            new_rows.extend(cur.fetchall())
        if not new_rows:
            break
        for r in new_rows:
            seen.add((r["db_name"], r["schema_name"], r["table_name"]))
        extras.extend(new_rows)
        frontier = new_rows
        if len(extras) >= max_extra:
            break
    return extras[:max_extra]


def retrieve_schema(
    question: str,
    k: int = 5,
    db_name: str | None = None,
    expand_fk: bool = True,
    fk_depth: int = 2,
    max_extra: int = 4,
) -> list[dict[str, Any]]:
    qvec = to_pgvector(embed_query(question))
    conn = get_store_conn()
    try:
        with _dict_cursor(conn) as cur:
            cur.execute(SEARCH_SQL, {"q": qvec, "db_name": db_name, "k": k})
            hits = [dict(r) for r in cur.fetchall()]
            if expand_fk and hits:
                hits += [dict(r) for r in _expand_related(cur, hits, fk_depth, max_extra)]
    finally:
        conn.close()
    return hits
