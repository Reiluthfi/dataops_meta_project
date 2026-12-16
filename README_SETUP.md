# DataOps Metadata Orchestration & Rule-Based Translation Pipeline

## Ringkasan Arsitektur
Proyek ini mengimplementasikan **Orkestrasi Metadata Berbasis DataOps** menggunakan **Apache Airflow** dan **Vector Database (`pgvector`)** pada lingkungan **Multi-DBMS** (PostgreSQL + MySQL/MariaDB), dilengkapi pipeline **translasi data antar-skema berbasis aturan (*rule-based SQL*)** dengan gerbang validasi (*dry-run* `ROLLBACK`) dan persetujuan manusia (*human-in-the-loop*).

## Prasyarat
- Linux / WSL2 Ubuntu dengan Docker & Docker Compose terpasang (`docker ps` jalan tanpa `sudo`)
- RAM minimal 4 GB (disarankan memakai `fallback/docker-compose.airflow.yaml` dengan `LocalExecutor` jika berjalan di VPS berkapasitas kecil)

## Cara Cepat Menjalankan
```bash
bash bootstrap.sh all          # stack -> seed -> airflow -> check
```

Per fase:
```bash
bash bootstrap.sh stack        # Jalankan container pg1 (pgvector), pg2, pg3, mysql_src, & pgAdmin
bash bootstrap.sh seed         # Isi skema tujuan, metadata_store, & data uji sumber
bash bootstrap.sh airflow      # Pasang DAG & jalankan Apache Airflow
bash bootstrap.sh check        # Verifikasi kesiapan seluruh layanan
```

## Struktur Direktori
- `stack/`: Compose database sumber (`pg2`, `pg3`, `mysql_src`), database tujuan (`pg1` + `pgvector`), dan `pgAdmin`
- `sql/`: Skema database tujuan, tabel `metadata_store`, tabel `mapping_proposals`, komentar deskriptif, dan data uji Multi-DBMS
- `airflow/dags/`: Library inti (`metadata_lib.py`), adapter Multi-DBMS (`adapters/`), DAG sinkronisasi metadata (`metadata_sync_dag.py`), dan 3 DAG translasi (`translation_dags.py`)
- `tools/`: Skrip demo alur metadata & *schema drift* (`demo_metadata.sh`) serta skrip pengujian skalabilitas baris & tabel (`benchmark_scaling.py`)
- `fallback/`: Compose Airflow mandiri dengan `LocalExecutor` (hemat RAM untuk deployment VPS)
