#!/usr/bin/env bash
# Demo pipeline DataOps metadata & schema drift (tanpa Ollama/NL2SQL).
#   bash demo_metadata.sh          -> cek isi metadata_store Multi-DBMS & semantic retrieval
#   bash demo_metadata.sh drift    -> simulasi perubahan skema (ALTER TABLE) & deteksi SHA-256
set -u
cd ~/airflow || { echo "Folder ~/airflow tidak ada"; exit 1; }
DC="docker compose"

psql1() { docker exec pg1 psql -U admin -d app_one -At -c "$1"; }
hash_products() {
  psql1 "SELECT left(schema_hash,12) FROM metadata_store.schema_embeddings WHERE db_name='app_one' AND table_name='products'"
}

echo "== 1. Ringkasan metadata_store Multi-DBMS =="
docker exec pg1 psql -U admin -d app_one -c \
  "SELECT dbms_type, db_name, count(*) AS tabel, max(updated_at AT TIME ZONE 'Asia/Jakarta')::timestamp(0) AS terakhir_update FROM metadata_store.schema_embeddings GROUP BY 1, 2 ORDER BY 1, 2;"

echo "== 2. Semantic Search Metadata Lintas DBMS =="
$DC exec -T airflow-scheduler python -c "
import sys; sys.path.insert(0, '/opt/airflow/dags')
import metadata_lib as lib
for h in lib.retrieve_schema('pemasok barang dan stok gudang', k=4):
    print(f\"{h['dbms_type']:<10} | {h['db_name']}.{h['schema_name']}.{h['table_name']:<16} | sim={h['similarity']:.4f}\")
"

if [ "${1:-}" = "drift" ]; then
  echo; echo "== 3. Simulasi Schema Drift =="
  before=$(hash_products)
  echo "  Hash awal products    : $before"
  psql1 "ALTER TABLE public.products ADD COLUMN IF NOT EXISTS weight_kg NUMERIC(8,2)" >/dev/null
  $DC exec -T airflow-scheduler airflow dags trigger metadata_sync_dag >/dev/null 2>&1
  sleep 10
  after=$(hash_products)
  echo "  Hash setelah ALTER    : $after"
  psql1 "ALTER TABLE public.products DROP COLUMN IF EXISTS weight_kg" >/dev/null
  $DC exec -T airflow-scheduler airflow dags trigger metadata_sync_dag >/dev/null 2>&1
  sleep 10
  restored=$(hash_products)
  echo "  Hash setelah rollback : $restored"
fi
