-- =====================================================================
-- 02_mapping_store.sql
-- Jalankan di app_one (pg1) SETELAH 01_metadata_store.sql.
-- =====================================================================
SET search_path = metadata_store, public;

CREATE TABLE IF NOT EXISTS metadata_store.mapping_proposals (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id       TEXT        NOT NULL,
    source_system  TEXT        NOT NULL,
    target_table   TEXT        NOT NULL,
    seq            INT         NOT NULL,
    sql_text       TEXT,
    status         TEXT        NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending','approved','rejected','applied','failed','skipped','superseded')),
    rehearsal_rows BIGINT,
    error          TEXT,
    rule_source    TEXT        NOT NULL DEFAULT 'rules',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at    TIMESTAMPTZ,
    applied_at     TIMESTAMPTZ,
    applied_rows   BIGINT
);

CREATE INDEX IF NOT EXISTS idx_mapping_proposals_status
    ON metadata_store.mapping_proposals (source_system, status, seq);

CREATE OR REPLACE VIEW metadata_store.v_mapping_review AS
SELECT id, source_system, target_table, seq, status, rehearsal_rows,
       left(error, 150) AS error, rule_source, created_at, sql_text
FROM metadata_store.mapping_proposals
WHERE status IN ('pending','approved','failed','skipped')
ORDER BY source_system, seq, id;

-- Role terbatas: hanya SELECT/INSERT di public (+ SELECT di schema staging_*).
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'meta_loader') THEN
    CREATE ROLE meta_loader NOLOGIN;
  END IF;
END $$;

GRANT USAGE ON SCHEMA public TO meta_loader;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO meta_loader;

CREATE EXTENSION IF NOT EXISTS postgres_fdw WITH SCHEMA metadata_store;
