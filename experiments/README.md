# Experiments Automation (`dataops_metadata_project`)

Folder ini diletakkan langsung di dalam root `dataops_metadata_project/experiments/` agar sejajar dengan `metadata_lib.py`, `adapters/`, `sql/`, dan `stack/`.

## Struktur Folder
- `experiments/reset_and_sync.sh` — Orkestrator reset database sumber/tujuan lewat `stack/docker-compose.yml` dan pemicu re-indexing (`CLI` atau `Airflow DAG`).
- `experiments/sync_metadata_cli.py` — Skrip Python yang menggunakan `PostgresAdapter`, `MySQLAdapter`, dan `metadata_lib.py` untuk membersihkan metadata/proposal lama lalu melakukan UPSERT ke `metadata_store.schema_embeddings`.
- `experiments/baseline/` — Template skenario default (merujuk/menggandakan struktur awal `sql/`).
- `experiments/exp_01_ecommerce/` — Contoh skenario variasi multi-sumber (`seed_pg2.sql`, `seed_pg3.sql`, `seed_mysql.sql`).

## Cara Menggunakan
1. Ekstrak folder `experiments/` ke dalam `dataops_metadata_project/`.
2. Beri izin eksekusi:
   ```bash
   chmod +x experiments/reset_and_sync.sh
   ```
3. Jalankan reset & sinkronisasi untuk satu sumber atau semua sumber sekaligus:
   ```bash
   # Reset hanya pg2 lalu re-index langsung via Python CLI
   ./experiments/reset_and_sync.sh exp_01_ecommerce pg2 public

   # Reset semua sumber (pg2, pg3, mysql) dan trigger Airflow DAG metadata_sync
   ./experiments/reset_and_sync.sh exp_01_ecommerce all public --airflow
   ```

## Catatan Penyesuaian Nama Method
Pastikan nama method pada `sync_metadata_cli.py` (seperti `adapter.extract_metadata(...)`, `metadata_lib.build_ddl_document(...)`, `metadata_lib.compute_schema_hash(...)`, dan `metadata_lib.generate_embedding(...)`) sesuai dengan nama fungsi aktual yang kamu definisikan di `adapters/` dan `metadata_lib.py`.
