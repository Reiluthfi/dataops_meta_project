'''Skrip pengujian akademis untuk Bab 4:
1) --mode rows   : membangkitkan data sintetis PII (10^2 s.d. 10^6 baris) pada database sumber
                    untuk menguji isolasi metadata (0% kebocoran data mentah).
2) --mode tables : membangkitkan tabel deret 2^n (1 s.d. 512 tabel) pada skema uji
                    untuk mengukur waktu ekstraksi metadata & indexing HNSW pgvector.

Contoh penggunaan:
  STORE_DSN=postgresql://admin:secret123@localhost:5433/app_two python benchmark_scaling.py --mode rows --count 100000
  STORE_DSN=postgresql://admin:secret123@localhost:5433/app_two python benchmark_scaling.py --mode tables --count 64
'''
from __future__ import annotations

import argparse
import os
import time


def get_conn(dsn: str):
    try:
        import psycopg
        return psycopg.connect(dsn)
    except ImportError:
        import psycopg2
        return psycopg2.connect(dsn)


def seed_exponential_rows(dsn: str, row_count: int) -> None:
    t0 = time.perf_counter()
    with get_conn(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute('''
                CREATE TABLE IF NOT EXISTS public.benchmark_pii_records (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    nik_sintetis VARCHAR(20) NOT NULL,
                    nama_lengkap VARCHAR(100) NOT NULL,
                    email_pribadi VARCHAR(120) NOT NULL,
                    saldo_rekening NUMERIC(14,2) NOT NULL
                )
            ''')
            cur.execute("TRUNCATE TABLE public.benchmark_pii_records RESTART IDENTITY")
            cur.execute(
                '''
                INSERT INTO public.benchmark_pii_records (nik_sintetis, nama_lengkap, email_pribadi, saldo_rekening)
                SELECT
                    '3273' || lpad(g::text, 12, '0'),
                    'Pengguna Uji ' || g::text,
                    'user' || g::text || '@uji-privasi.id',
                    (g % 10000) * 1500.00
                FROM generate_series(1, %s) AS g
                ''',
                (row_count,),
            )
        conn.commit()
    elapsed = time.perf_counter() - t0
    print(f"[OK] Selesai membangkitkan {row_count:,} baris PII sintetis dalam {elapsed:.2f} detik.")


def seed_exponential_tables(dsn: str, table_count: int) -> None:
    t0 = time.perf_counter()
    with get_conn(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS bench_scale CASCADE")
            cur.execute("CREATE SCHEMA bench_scale")
            for i in range(1, table_count + 1):
                cur.execute(
                    f'''
                    CREATE TABLE bench_scale.entity_{i:03d} (
                        id BIGINT PRIMARY KEY,
                        kode_entitas VARCHAR(30) NOT NULL,
                        deskripsi TEXT,
                        nilai NUMERIC(12,2) DEFAULT 0,
                        dibuat_pada TIMESTAMPTZ DEFAULT now()
                    )
                    '''
                )
        conn.commit()
    elapsed = time.perf_counter() - t0
    print(f"[OK] Selesai membuat {table_count} tabel pada skema bench_scale dalam {elapsed:.2f} detik.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark & privacy isolation data generator")
    parser.add_argument("--mode", choices=["rows", "tables"], required=True)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--dsn", default=os.getenv("STORE_DSN", "postgresql://admin:secret123@localhost:5433/app_two"))
    args = parser.parse_args()

    if args.mode == "rows":
        seed_exponential_rows(args.dsn, args.count)
    else:
        seed_exponential_tables(args.dsn, args.count)


if __name__ == "__main__":
    main()
