-- Seed Eksperimen PostgreSQL 3 (Sumber 2)
CREATE TABLE IF NOT EXISTS customers (
    cust_id SERIAL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email_addr VARCHAR(255) UNIQUE NOT NULL,
    created_ts TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    ord_id SERIAL PRIMARY KEY,
    cust_id INT NOT NULL REFERENCES customers(cust_id),
    grand_total NUMERIC(12, 2) NOT NULL,
    ord_status VARCHAR(30) DEFAULT 'completed',
    ordered_at TIMESTAMP DEFAULT NOW()
);

TRUNCATE TABLE orders, customers RESTART IDENTITY CASCADE;

INSERT INTO customers (full_name, email_addr) VALUES
    ('Budi Santoso', 'budi@example.com'),
    ('Siti Aminah', 'siti@example.com');

INSERT INTO orders (cust_id, grand_total, ord_status) VALUES
    (1, 500000.00, 'completed'),
    (2, 225000.00, 'processing');
