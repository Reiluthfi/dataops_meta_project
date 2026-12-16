-- =====================================================================
-- 01_metadata_store.sql
-- Jalankan di database app_one (pg1) sebagai superuser (admin).
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS metadata_store;

-- Ekstensi dipasang di schema metadata_store agar aman saat DROP SCHEMA public CASCADE.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA metadata_store;

ALTER DATABASE app_one SET search_path = public, metadata_store;
SET search_path = metadata_store, public;

CREATE TABLE IF NOT EXISTS metadata_store.schema_embeddings (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    db_name       TEXT        NOT NULL,
    dbms_type     TEXT        NOT NULL DEFAULT 'postgresql', -- postgresql | mysql
    schema_name   TEXT        NOT NULL,
    table_name    TEXT        NOT NULL,
    source_system TEXT        NOT NULL,
    schema_hash   CHAR(64)    NOT NULL,   -- SHA-256 dari ddl_document (deteksi schema drift)
    ddl_document  TEXT        NOT NULL,   -- teks DDL terstandarisasi lintas DBMS
    fk_tables     TEXT[]      NOT NULL DEFAULT '{}',
    embedding     vector(768) NOT NULL,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_schema_embeddings UNIQUE (db_name, schema_name, table_name)
);

CREATE INDEX IF NOT EXISTS idx_schema_embeddings_hnsw
    ON metadata_store.schema_embeddings
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_schema_embeddings_db
    ON metadata_store.schema_embeddings (db_name);

-- Role read-only untuk pengujian akses aman (0% kebocoran tulis/data mentah)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'meta_ro') THEN
    CREATE ROLE meta_ro LOGIN PASSWORD 'change_me';
  END IF;
END $$;

GRANT CONNECT ON DATABASE app_one TO meta_ro;
GRANT USAGE ON SCHEMA public TO meta_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO meta_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO meta_ro;
ALTER ROLE meta_ro SET statement_timeout = '10s';
ALTER ROLE meta_ro SET default_transaction_read_only = on;
