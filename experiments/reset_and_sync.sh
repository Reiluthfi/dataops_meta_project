#!/usr/bin/env bash
set -euo pipefail

# Penggunaan:
#   ./experiments/reset_and_sync.sh <scenario> <target: pg2|pg3|mysql|dest|all> [schema_name] [--airflow]
# Contoh:
#   ./experiments/reset_and_sync.sh exp_01_ecommerce pg2 public
#   ./experiments/reset_and_sync.sh exp_01_ecommerce all public --airflow

SCENARIO=${1:-"baseline"}
TARGET=${2:-"all"}
SCHEMA_NAME=${3:-"public"}
TRIGGER_MODE=${4:-"--cli"}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
EXP_DIR="${SCRIPT_DIR}/${SCENARIO}"
COMPOSE_FILE="${ROOT_DIR}/stack/docker-compose.yml"

if [ ! -d "$EXP_DIR" ]; then
  echo "[ERROR] Direktori skenario '$EXP_DIR' tidak ditemukan."
  exit 1
fi

reset_pg_source() {
  local service_name=$1
  local db_name=$2
  local seed_file=$3
  local schema=$4

  if [ ! -f "$seed_file" ]; then
    echo "[SKIP] File $seed_file tidak ditemukan untuk $service_name."
    return
  fi

  echo "=== Reset PostgreSQL ($service_name / $db_name.$schema) & Load $(basename "$seed_file") ==="
  docker compose -f "$COMPOSE_FILE" exec -T "$service_name" psql -U postgres -d "$db_name" -v ON_ERROR_STOP=1 <<EOF
DROP SCHEMA IF EXISTS ${schema} CASCADE;
CREATE SCHEMA ${schema};
SET search_path TO ${schema};
EOF
  docker compose -f "$COMPOSE_FILE" exec -T "$service_name" psql -U postgres -d "$db_name" -v ON_ERROR_STOP=1 < "$seed_file"
}

reset_mysql_source() {
  local service_name=$1
  local db_name=$2
  local seed_file=$3

  if [ ! -f "$seed_file" ]; then
    echo "[SKIP] File $seed_file tidak ditemukan untuk $service_name."
    return
  fi

  echo "=== Reset MySQL ($service_name / $db_name) & Load $(basename "$seed_file") ==="
  docker compose -f "$COMPOSE_FILE" exec -T "$service_name" mysql -uroot -proot <<EOF
DROP DATABASE IF EXISTS \`${db_name}\`;
CREATE DATABASE \`${db_name}\`;
EOF
  docker compose -f "$COMPOSE_FILE" exec -T "$service_name" mysql -uroot -proot "$db_name" < "$seed_file"
}

reset_dest_schema() {
  local dest_file="${EXP_DIR}/00_dest_schema.sql"
  if [ ! -f "$dest_file" ]; then
    dest_file="${ROOT_DIR}/sql/00_dest_schema.sql"
  fi
  echo "=== Reset Skema Operasional Tujuan ($SCHEMA_NAME) tanpa menghapus metadata_store/mapping_store ==="
  docker compose -f "$COMPOSE_FILE" exec -T dest_pg psql -U postgres -d dest_db -v ON_ERROR_STOP=1 <<EOF
DROP SCHEMA IF EXISTS ${SCHEMA_NAME} CASCADE;
CREATE SCHEMA ${SCHEMA_NAME};
SET search_path TO ${SCHEMA_NAME};
EOF
  docker compose -f "$COMPOSE_FILE" exec -T dest_pg psql -U postgres -d dest_db -v ON_ERROR_STOP=1 < "$dest_file"
}

case "$TARGET" in
  pg2)
    reset_pg_source "pg2" "${PG2_DB_NAME:-source_pg2}" "${EXP_DIR}/seed_pg2.sql" "$SCHEMA_NAME"
    ;;
  pg3)
    reset_pg_source "pg3" "${PG3_DB_NAME:-source_pg3}" "${EXP_DIR}/seed_pg3.sql" "$SCHEMA_NAME"
    ;;
  mysql)
    reset_mysql_source "mysql" "${MYSQL_DB_NAME:-source_mysql}" "${EXP_DIR}/seed_mysql.sql"
    ;;
  dest)
    reset_dest_schema
    ;;
  all)
    reset_pg_source "pg2" "${PG2_DB_NAME:-source_pg2}" "${EXP_DIR}/seed_pg2.sql" "$SCHEMA_NAME"
    reset_pg_source "pg3" "${PG3_DB_NAME:-source_pg3}" "${EXP_DIR}/seed_pg3.sql" "$SCHEMA_NAME"
    reset_mysql_source "mysql" "${MYSQL_DB_NAME:-source_mysql}" "${EXP_DIR}/seed_mysql.sql"
    ;;
  *)
    echo "[ERROR] Target tidak valid: $TARGET (pilih: pg2 | pg3 | mysql | dest | all)"
    exit 1
    ;;
esac

if [ "$TRIGGER_MODE" == "--airflow" ]; then
  echo "=== Memicu Airflow DAG metadata_sync ==="
  docker compose -f "$COMPOSE_FILE" exec -T airflow-webserver airflow dags trigger metadata_sync
else
  echo "=== Menjalankan Re-indexing Langsung via CLI (sync_metadata_cli.py) ==="
  python3 "${SCRIPT_DIR}/sync_metadata_cli.py" --target "$TARGET" --schema "$SCHEMA_NAME" --clean-proposals
fi

echo "=== Selesai! Skenario '$SCENARIO' untuk target '$TARGET' siap diuji. ==="
