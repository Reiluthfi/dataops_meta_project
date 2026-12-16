-- pg3 / app_three : sistem legacy internasional (penamaan Inggris, USD)
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;

CREATE TABLE customers (
    customer_id  VARCHAR(10) PRIMARY KEY,
    first_name   VARCHAR(50) NOT NULL,
    last_name    VARCHAR(50),
    email        VARCHAR(120),
    phone        VARCHAR(25),
    city         VARCHAR(60),
    country_code CHAR(2),
    birth_date   DATE,
    is_vip       BOOLEAN DEFAULT false
);
CREATE TABLE products (
    product_id   INT PRIMARY KEY,
    sku          VARCHAR(20) NOT NULL,
    title        VARCHAR(150) NOT NULL,
    category     TEXT,
    price_usd    NUMERIC(10,2) NOT NULL,
    qty_on_hand  SMALLINT DEFAULT 0,
    active       BOOLEAN DEFAULT true
);
CREATE TABLE orders (
    order_id    INT PRIMARY KEY,
    customer_id VARCHAR(10) REFERENCES customers(customer_id),
    ordered_at  TIMESTAMPTZ NOT NULL,
    status      SMALLINT NOT NULL,
    total_usd   NUMERIC(10,2) DEFAULT 0
);
CREATE TABLE order_lines (
    line_id        SERIAL PRIMARY KEY,
    order_id       INT REFERENCES orders(order_id),
    product_id     INT REFERENCES products(product_id),
    quantity       SMALLINT NOT NULL,
    unit_price_usd NUMERIC(10,2) NOT NULL
);
CREATE TABLE reviews (
    review_id   SERIAL PRIMARY KEY,
    product_id  INT REFERENCES products(product_id),
    customer_id VARCHAR(10) REFERENCES customers(customer_id),
    rating      SMALLINT CHECK (rating BETWEEN 1 AND 5),
    comment     TEXT,
    created_at  TIMESTAMPTZ DEFAULT now()
);

INSERT INTO customers VALUES
('C-0001','Budi',  'Santoso','budi@mail.com',          '+62 812 1111 0001','Jakarta',      'ID','1990-04-12',true),
('C-0002','Siti',  'Aminah', 'siti@mail.com',          '+62 813 2222 0002','Bandung',      'ID','1992-08-30',false),
('C-0003','John',  'Miller', 'john.miller@example.com','+1 415 555 0101',  'San Francisco','US','1985-01-23',true),
('C-0004','Emma',  'Wilson', 'emma.w@example.com',     '+44 20 7946 0958', 'London',       'GB','1991-11-05',false),
('C-0005','Hiro',  'Tanaka', 'hiro.t@example.com',     '+81 3 1234 5678',  'Tokyo',        'JP','1988-06-17',false),
('C-0006','Ayu',   'Lestari','Ayu@Mail.com',           '',                 'Surabaya',     'ID',NULL,false),
('C-0007','Maria', 'Garcia', 'maria.g@example.com',    NULL,               'Madrid',       'ES','1995-03-09',true);

INSERT INTO products VALUES
(101,'LP-001','Asus Vivobook Laptop','Electronics',550.00, 12,true),
(102,'MS-001','Wireless Mouse',      'Accessories',  9.99,200,true),
(103,'HD-001','Gaming Headset',      'Accessories', 29.50, 80,true),
(104,'WC-001','HD Webcam',           'Accessories', 22.00,  0,false),
(105,'SS-001','SSD 512GB NVMe',      'Components',  48.00, 60,true),
(106,'CH-001','Ergonomic Chair',     'Furniture',  189.00, 15,true);

INSERT INTO orders (order_id, customer_id, ordered_at, status) VALUES
(5001,'C-0001','2026-10-03 09:15:00+07',3),
(5002,'C-0003','2026-10-06 14:30:00-08',3),
(5003,'C-0004','2026-10-11 08:00:00+00',2),
(5004,'C-0005','2026-10-15 20:45:00+09',1),
(5005,'C-0002','2026-10-22 11:10:00+07',0),
(5006,'C-0007','2026-11-01 16:20:00+01',9),
(5007,'C-0003','2026-11-08 10:05:00-08',3);

INSERT INTO order_lines (order_id, product_id, quantity, unit_price_usd) VALUES
(5001,101,1,550.00),(5001,102,1,9.99),
(5002,103,2,29.50),(5002,106,1,189.00),
(5003,105,1,48.00),
(5004,102,3,9.99),(5004,103,1,29.50),
(5005,101,1,550.00),
(5006,106,2,189.00),
(5007,105,2,48.00),(5007,102,1,9.99);

UPDATE orders o SET total_usd = (SELECT SUM(quantity * unit_price_usd) FROM order_lines WHERE order_id = o.order_id);

INSERT INTO reviews (product_id, customer_id, rating, comment, created_at) VALUES
(101,'C-0001',5,'Fast and light',   '2026-10-10 10:00:00+07'),
(102,'C-0003',4,'Works fine',       '2026-10-14 09:00:00-08'),
(106,'C-0003',5,'Very comfy',       '2026-10-20 18:30:00-08'),
(105,'C-0004',3,'Okay speed',       '2026-10-25 12:00:00+00'),
(103,'C-0005',4,NULL,               '2026-10-28 21:00:00+09');
