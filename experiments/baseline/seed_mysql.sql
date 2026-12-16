-- Seed Eksperimen MySQL/MariaDB (Sumber 3)
CREATE TABLE IF NOT EXISTS tbl_user (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    user_name VARCHAR(150) NOT NULL,
    user_email VARCHAR(255) NOT NULL UNIQUE,
    reg_date DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tbl_sales (
    sales_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount DECIMAL(12, 2) NOT NULL,
    pay_status VARCHAR(30) DEFAULT 'PAID',
    sales_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES tbl_user(user_id)
);

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE tbl_sales;
TRUNCATE TABLE tbl_user;
SET FOREIGN_KEY_CHECKS = 1;

INSERT INTO tbl_user (user_name, user_email) VALUES
    ('Dewi Lestari', 'dewi@toko.id'),
    ('Fajar Nugroho', 'fajar@toko.id');

INSERT INTO tbl_sales (user_id, amount, pay_status) VALUES
    (1, 420000.00, 'PAID'),
    (2, 150000.00, 'UNPAID');
