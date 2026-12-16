-- Seed Eksperimen PostgreSQL 2 (Sumber 1)
CREATE TABLE IF NOT EXISTS pelanggan (
    id_pelanggan SERIAL PRIMARY KEY,
    nama_lengkap VARCHAR(150) NOT NULL,
    surel VARCHAR(255) UNIQUE NOT NULL,
    dibuat_pada TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS transaksi (
    id_transaksi SERIAL PRIMARY KEY,
    id_pelanggan INT NOT NULL REFERENCES pelanggan(id_pelanggan),
    total_bayar NUMERIC(12, 2) NOT NULL,
    status_transaksi VARCHAR(30) DEFAULT 'selesai',
    waktu_transaksi TIMESTAMP DEFAULT NOW()
);

TRUNCATE TABLE transaksi, pelanggan RESTART IDENTITY CASCADE;

INSERT INTO pelanggan (nama_lengkap, surel) VALUES
    ('Andi Pratama', 'andi@contoh.id'),
    ('Rina Kusuma', 'rina@contoh.id');

INSERT INTO transaksi (id_pelanggan, total_bayar, status_transaksi) VALUES
    (1, 350000.00, 'selesai'),
    (2, 180000.00, 'pending');
