-- mysql_src / app_four : sumber MySQL 8.0 untuk pembuktian Multi-DBMS
DROP TABLE IF EXISTS gudang_stok;
DROP TABLE IF EXISTS pemasok_lokal;

CREATE TABLE pemasok_lokal (
    id_pemasok   INT AUTO_INCREMENT PRIMARY KEY,
    nama_vendor  VARCHAR(120) NOT NULL COMMENT 'Nama perusahaan pemasok lokal',
    email_pic    VARCHAR(100),
    wilayah      VARCHAR(60)
) COMMENT='Daftar pemasok dari sistem inventaris MySQL';

CREATE TABLE gudang_stok (
    id_barang    INT AUTO_INCREMENT PRIMARY KEY,
    kode_sku     VARCHAR(30) NOT NULL UNIQUE,
    nama_barang  VARCHAR(150) NOT NULL,
    harga_beli   DECIMAL(14,2) NOT NULL,
    jumlah_unit  INT NOT NULL DEFAULT 0,
    id_pemasok   INT,
    CONSTRAINT fk_gudang_pemasok FOREIGN KEY (id_pemasok) REFERENCES pemasok_lokal(id_pemasok)
) COMMENT='Stok barang gudang pada engine MySQL';

INSERT INTO pemasok_lokal (nama_vendor, email_pic, wilayah) VALUES
('PT Nusantara Logistik', 'pic@nusantara.co.id', 'Bandung'),
('CV Mitra Hardware',     'sales@mitra-hw.id',   'Surabaya');

INSERT INTO gudang_stok (kode_sku, nama_barang, harga_beli, jumlah_unit, id_pemasok) VALUES
('MY-001', 'Router WiFi 6 Dual Band', 950000.00, 30, 1),
('MY-002', 'Switch Gigabit 8 Port',     420000.00, 45, 2);

GRANT SELECT ON app_four.* TO 'meta_reader'@'%';
FLUSH PRIVILEGES;
