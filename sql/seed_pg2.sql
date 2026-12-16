-- pg2 / app_two : cabang Indonesia (penamaan lokal, IDR)
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;

CREATE TABLE suppliers (
    id     SERIAL PRIMARY KEY,
    nama   VARCHAR(100) NOT NULL,
    kontak VARCHAR(50),
    kota   VARCHAR(50)
);
CREATE TABLE customers (
    id         SERIAL PRIMARY KEY,
    nama       VARCHAR(100) NOT NULL,
    email      VARCHAR(100),
    telepon    VARCHAR(20),
    kota       VARCHAR(50),
    created_at TIMESTAMP DEFAULT now()
);
CREATE TABLE products (
    id          SERIAL PRIMARY KEY,
    kode        VARCHAR(20) NOT NULL,
    nama        VARCHAR(100) NOT NULL,
    kategori    VARCHAR(50),
    harga       NUMERIC(12,2) NOT NULL,
    stok        INT DEFAULT 0,
    supplier_id INT REFERENCES suppliers(id)
);
CREATE TABLE orders (
    id          SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(id),
    tanggal     DATE NOT NULL,
    status      VARCHAR(15),
    total       NUMERIC(14,2) DEFAULT 0
);
CREATE TABLE order_items (
    id         SERIAL PRIMARY KEY,
    order_id   INT REFERENCES orders(id),
    product_id INT REFERENCES products(id),
    qty        INT NOT NULL,
    harga      NUMERIC(12,2) NOT NULL
);

INSERT INTO suppliers (nama, kontak, kota) VALUES
('PT Maju Jaya',        'maju@supplier.id',   'Jakarta'),
('CV Sentosa Tech',     'sentosa@supplier.id','Surabaya'),
('Bali Digital Supply', 'bali@supplier.id',   'Denpasar');

INSERT INTO customers (nama, email, telepon, kota) VALUES
('Budi Santoso',   'budi@mail.com',   '0812-1111-0001', 'Jakarta'),
('Siti Aminah',    'siti@mail.com',   '0813-2222-0002', 'Bandung'),
('Made Wirawan',   'made@mail.com',   '0821-3333-0003', 'Denpasar'),
('Ayu Lestari',    'ayu@mail.com',    '0857-4444-0004', 'Surabaya'),
('Rizky Pratama',  'rizky@mail.com',  '0878-5555-0005', 'Yogyakarta'),
('Dewi Anggraini', 'dewi@mail.com',   NULL,             'Medan'),
('Komang Arta',    NULL,              '0819-6666-0007', 'Denpasar'),
('Agus Setiawan',  'AGUS@MAIL.COM ',  '0896-7777-0008', 'Semarang');

INSERT INTO products (kode, nama, kategori, harga, stok, supplier_id) VALUES
('LP-001','Laptop Asus Vivobook','Elektronik', 8500000, 15, 1),
('MS-001','Mouse Wireless',      'Aksesoris',   150000,100, 2),
('KB-001','Keyboard Mechanical', 'Aksesoris',   650000, 40, 2),
('MN-001','Monitor 24 Inch',     'Elektronik', 2100000, 25, 1),
('SS-001','SSD 512GB',           'Komponen',    750000, 50, 3),
('RM-001','RAM 16GB DDR4',       'Komponen',    900000, 45, 3);

INSERT INTO orders (customer_id, tanggal, status) VALUES
(1,'2026-10-02','selesai'),
(2,'2026-10-05','selesai'),
(3,'2026-10-09','dikirim'),
(4,'2026-10-12','pending'),
(1,'2026-10-20','selesai'),
(5,'2026-10-25','batal'),
(6,'2026-11-03','dikirim');

INSERT INTO order_items (order_id, product_id, qty, harga) VALUES
(1,1,1,8500000),(1,2,2,150000),
(2,3,1,650000),
(3,4,2,2100000),
(4,5,1,750000),(4,6,2,900000),
(5,2,1,150000),
(6,1,1,8500000),
(7,3,1,650000),(7,2,3,150000);

UPDATE orders o SET total = (SELECT SUM(qty * harga) FROM order_items WHERE order_id = o.id);
