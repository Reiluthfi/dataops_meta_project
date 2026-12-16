#!/usr/bin/env bash
# Setup otomatis pipeline DataOps Metadata & Rule-Based Translation.
#
#   bash bootstrap.sh all       # stack -> seed -> airflow -> check
#   bash bootstrap.sh stack     # jalankan container DB & pgAdmin
#   bash bootstrap.sh seed      # isi skema & data uji (MENGHAPUS schema public di DB target/sumber)
#   bash bootstrap.sh airflow   # salin DAG/adapter & jalankan Airflow
#   bash bootstrap.sh check     # cek kesiapan layanan
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACK_DIR="${STACK_DIR:-$HOME/dataops-stack}"
AF_DIR="${AF_DIR:-$HOME/airflow}"
PGU="admin"

say()  { printf '\n\033[1m== %s ==\033[0m\n' "$*"; }
ok()   { echo "  [OK]        $*"; }
warn() { echo "  [PERHATIAN] $*"; }
die()  { echo "  [GAGAL]     $*" >&2; exit 1; }

need_docker() {
  command -v docker >/dev/null 2>&1 || die "Perintah docker tidak ditemukan."
  docker info >/dev/null 2>&1 || die "Docker daemon tidak dapat diakses."
}

wait_pg() {
  for _ in $(seq 1 60); do
    docker exec "$1" pg_isready -U "$PGU" -d "$2" >/dev/null 2>&1 && return 0
    sleep 2
  done
  die "$1 tidak siap setelah 2 menit."
}

wait_mysql() {
  for _ in $(seq 1 60); do
    docker exec "$1" mysqladmin ping -h 127.0.0.1 -u root -psecret123 --silent >/dev/null 2>&1 && return 0
    sleep 2
  done
  die "$1 (MySQL) tidak siap setelah 2 menit."
}

psql_file() {
  sed 's/\r$//' "$3" | docker exec -i "$1" psql -U "$PGU" -d "$2" -v ON_ERROR_STOP=1 -q -f - >/dev/null \
    && ok "$2 <- $(basename "$3")" || die "$(basename "$3") gagal di $2"
}

mysql_file() {
  sed 's/\r$//' "$3" | docker exec -i "$1" mysql -u root -psecret123 "$2" >/dev/null \
    && ok "$2 (MySQL) <- $(basename "$3")" || die "$(basename "$3") gagal di MySQL $2"
}

phase_stack() {
  say "1. Stack Database Multi-DBMS (pg1 pgvector, pg2, pg3, mysql_src, pgAdmin)"
  need_docker
  mkdir -p "$STACK_DIR"
  cp "$ROOT/stack/docker-compose.yml" "$STACK_DIR/docker-compose.yml"
  [ -f "$STACK_DIR/.env" ] || cp "$ROOT/stack/.env" "$STACK_DIR/.env"
  sed -i 's/\r$//' "$STACK_DIR/docker-compose.yml" "$STACK_DIR/.env"
  ( cd "$STACK_DIR" && docker compose up -d ) || die "docker compose up gagal di $STACK_DIR"

  for pair in pg1:app_one pg2:app_two pg3:app_three; do
    wait_pg "${pair%%:*}" "${pair##*:}"
    ok "${pair%%:*} siap"
  done
  wait_mysql mysql_src
  ok "mysql_src siap"

  n=$(docker exec pg1 psql -U "$PGU" -d app_one -Atc "SELECT count(*) FROM pg_available_extensions WHERE name='vector'" 2>/dev/null)
  [ "${n:-0}" = "1" ] && ok "pgvector tersedia di pg1" || die "pgvector tidak ditemukan pada image pg1"
}

phase_seed() {
  say "2. Inisialisasi Skema & Data Uji"
  need_docker
  if [ "${YES:-0}" != "1" ]; then
    echo "  Fase ini akan mereset skema pada app_one, app_two, app_three, dan app_four."
    read -r -p "  Lanjut? [y/N] " a
    [ "$a" = "y" ] || [ "$a" = "Y" ] || die "Dibatalkan"
  fi
  S="$ROOT/sql"
  psql_file pg2 app_two   "$S/seed_pg2.sql"
  psql_file pg3 app_three "$S/seed_pg3.sql"
  mysql_file mysql_src app_four "$S/seed_mysql.sql"
  psql_file pg1 app_one   "$S/00_dest_schema.sql"
  psql_file pg1 app_one   "$S/01_metadata_store.sql"
  psql_file pg1 app_one   "$S/02_mapping_store.sql"
  psql_file pg1 app_one   "$S/03_table_comments.sql"
}

phase_airflow() {
  say "3. Apache Airflow"
  need_docker
  docker network inspect dbnet >/dev/null 2>&1 || die "Jaringan dbnet belum ada. Jalankan fase stack terlebih dahulu."
  mkdir -p "$AF_DIR"/{dags,dags/adapters,logs,plugins,config}
  cp "$ROOT"/airflow/dags/*.py "$AF_DIR/dags/"
  cp "$ROOT"/airflow/dags/adapters/*.py "$AF_DIR/dags/adapters/"
  cp "$ROOT"/tools/*.sh "$ROOT"/tools/*.py "$AF_DIR/" 2>/dev/null || true
  sed -i 's/\r$//' "$AF_DIR"/dags/*.py "$AF_DIR"/dags/adapters/*.py "$AF_DIR"/*.sh 2>/dev/null || true
  [ -f "$AF_DIR/.env" ] || echo "AIRFLOW_UID=$(id -u)" > "$AF_DIR/.env"

  if [ ! -s "$AF_DIR/docker-compose.yaml" ]; then
    if [ -s "$ROOT/airflow/docker-compose.yaml" ]; then
      cp "$ROOT/airflow/docker-compose.yaml" "$AF_DIR/docker-compose.yaml"
    else
      cp "$ROOT/fallback/docker-compose.airflow.yaml" "$AF_DIR/docker-compose.yaml"
      ok "Memakai compose Airflow LocalExecutor (hemat RAM)"
    fi
  fi
  sed -i 's/\r$//' "$AF_DIR/docker-compose.yaml"

  if grep -q "airflow-apiserver" "$AF_DIR/docker-compose.yaml"; then
    cp "$ROOT/airflow/docker-compose.override.yaml" "$AF_DIR/docker-compose.override.yaml"
    sed -i 's/\r$//' "$AF_DIR/docker-compose.override.yaml"
    ok "Override koneksi Multi-DBMS & dbnet dipasang"
  fi

  cd "$AF_DIR" || die "Folder $AF_DIR tidak dapat dibuka"
  docker compose up airflow-init >/dev/null 2>&1 && ok "airflow-init selesai" || die "airflow-init gagal"
  docker compose up -d >/dev/null 2>&1 || die "docker compose up -d gagal di $AF_DIR"

  echo "  Menunggu DAG terbaca..."
  for _ in $(seq 1 24); do
    docker compose exec -T airflow-scheduler airflow dags list 2>/dev/null | grep -q metadata_sync_dag && break
    sleep 5
  done
  docker compose exec -T airflow-scheduler airflow dags unpause metadata_sync_dag >/dev/null 2>&1 || true
  docker compose exec -T airflow-scheduler airflow dags trigger metadata_sync_dag >/dev/null 2>&1 \
    && ok "DAG metadata_sync_dag dipicu" || warn "Trigger manual lewat UI http://localhost:8080"
}

phase_check() {
  say "4. Cek Kesiapan"
  need_docker
  for c in pg1 pg2 pg3 mysql_src pgadmin; do
    [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = "true" ] && ok "Container $c jalan" || warn "Container $c mati"
  done
  v=$(docker exec pg1 psql -U "$PGU" -d app_one -Atc "SELECT extnamespace::regnamespace FROM pg_extension WHERE extname='vector'" 2>/dev/null)
  [ "$v" = "metadata_store" ] && ok "pgvector terpasang di schema metadata_store" || warn "pgvector belum terpasang"
  n=$(docker exec pg1 psql -U "$PGU" -d app_one -Atc "SELECT count(*) FROM metadata_store.schema_embeddings" 2>/dev/null)
  echo "  Baris di metadata_store.schema_embeddings: ${n:-?}"
  echo "  pgAdmin : http://localhost:5050  (admin@local.dev / admin123)"
  echo "  Airflow : http://localhost:8080  (airflow / airflow)"
}

case "${1:-}" in
  stack)   phase_stack ;;
  seed)    phase_seed ;;
  airflow) phase_airflow ;;
  check)   phase_check ;;
  all)     phase_stack; phase_seed; phase_airflow; phase_check ;;
  *)       sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 1 ;;
esac
