-- MySQL 8.4. Three databases: raw files land in staging, checked rows live in core, personal data lives encrypted in the vault.
DROP DATABASE IF EXISTS bank_staging;
DROP DATABASE IF EXISTS bank_core;
DROP DATABASE IF EXISTS bank_vault;
CREATE DATABASE bank_staging;
CREATE DATABASE bank_core;
CREATE DATABASE bank_vault;

-- Staging accepts what the files contain, right or wrong.
CREATE TABLE bank_staging.branch   (branch_code VARCHAR(10), branch_name VARCHAR(60), country VARCHAR(40));
CREATE TABLE bank_staging.customer (customer_id INT, full_name VARCHAR(120), email VARCHAR(160), tax_ref VARCHAR(20),
                                    birth_date VARCHAR(10), country VARCHAR(40), branch_code VARCHAR(10), joined_on DATE);
CREATE TABLE bank_staging.account  (account_no VARCHAR(12), customer_id INT, account_type VARCHAR(20), opened_on DATE,
                                    opening_balance DECIMAL(14,2), KEY (account_no));
CREATE TABLE bank_staging.txn      (transaction_id INT PRIMARY KEY, account_no VARCHAR(12), posted_at DATETIME, value_date DATE,
                                    type VARCHAR(12), channel VARCHAR(12), amount DECIMAL(14,2), KEY (account_no, posted_at));
CREATE TABLE bank_staging.flag     (check_name VARCHAR(40), record_id INT, PRIMARY KEY (check_name, record_id), KEY (record_id));

-- Core refuses what staging accepts.
CREATE TABLE bank_core.branch (
  branch_code VARCHAR(10) PRIMARY KEY, branch_name VARCHAR(60) NOT NULL, country VARCHAR(40) NOT NULL);
CREATE TABLE bank_core.customer (
  customer_id INT PRIMARY KEY, branch_code VARCHAR(10) NOT NULL, country VARCHAR(40) NOT NULL, joined_on DATE NOT NULL,
  birth_year SMALLINT NULL COMMENT 'NULL when the file had no usable birth date (the full date is in the vault)',
  FOREIGN KEY (branch_code) REFERENCES bank_core.branch (branch_code));
CREATE TABLE bank_core.account (
  account_no VARCHAR(12) PRIMARY KEY, customer_id INT NOT NULL,
  account_type ENUM('Savings','Current','Business') NOT NULL, opened_on DATE NOT NULL, opening_balance DECIMAL(14,2) NOT NULL,
  FOREIGN KEY (customer_id) REFERENCES bank_core.customer (customer_id));
CREATE TABLE bank_core.txn (
  transaction_id INT PRIMARY KEY, account_no VARCHAR(12) NOT NULL, posted_at DATETIME NOT NULL, value_date DATE NOT NULL,
  type ENUM('Deposit','Withdrawal') NOT NULL, channel VARCHAR(12) NOT NULL, amount DECIMAL(14,2) NOT NULL,
  corrected_by VARCHAR(40) NULL COMMENT 'the check that corrected this row, if any',
  FOREIGN KEY (account_no) REFERENCES bank_core.account (account_no),
  CONSTRAINT amount_is_positive CHECK (amount > 0),
  CONSTRAINT not_valued_in_the_future CHECK (value_date <= DATE(posted_at)),
  KEY (value_date));
CREATE TABLE bank_core.held (
  transaction_id INT PRIMARY KEY, reasons VARCHAR(120) NOT NULL, account_no VARCHAR(12) NOT NULL, posted_at DATETIME NOT NULL,
  value_date DATE NOT NULL, type VARCHAR(12) NOT NULL, channel VARCHAR(12) NOT NULL, amount DECIMAL(14,2) NOT NULL);

-- The database stores ciphertext only. The key stays with the application.
CREATE TABLE bank_vault.customer_pii (
  customer_id INT PRIMARY KEY, full_name VARBINARY(400) NOT NULL, email VARBINARY(400) NOT NULL, tax_ref VARBINARY(100) NOT NULL,
  birth_date VARBINARY(60) NOT NULL, email_index BINARY(32) NOT NULL, UNIQUE KEY (email_index));

-- What an analyst may see: totals by branch and month, and only for groups of at least five customers.
CREATE VIEW bank_core.branch_month AS
SELECT c.branch_code, DATE_FORMAT(t.value_date, '%Y-%m') AS month, t.type, COUNT(*) AS transactions, SUM(t.amount) AS amount
FROM bank_core.txn t
JOIN bank_core.account a USING (account_no)
JOIN bank_core.customer c USING (customer_id)
GROUP BY c.branch_code, month, t.type
HAVING COUNT(DISTINCT c.customer_id) >= 5;
