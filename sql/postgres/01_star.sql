-- PostgreSQL 17. The warehouse has no names, no contact data and no full birth dates: they never leave MySQL's vault.
DROP SCHEMA IF EXISTS dw CASCADE;
CREATE SCHEMA dw;
CREATE TABLE dw.dim_date (
  date_key int PRIMARY KEY, day date NOT NULL UNIQUE, year smallint NOT NULL, quarter smallint NOT NULL, month smallint NOT NULL,
  is_weekend boolean NOT NULL);
CREATE TABLE dw.dim_branch (branch_key smallserial PRIMARY KEY, branch_code text NOT NULL UNIQUE, branch_name text NOT NULL, country text NOT NULL);
CREATE TABLE dw.dim_account (
  account_key serial PRIMARY KEY, account_no text NOT NULL UNIQUE, account_type text NOT NULL,
  branch_key smallint NOT NULL REFERENCES dw.dim_branch, age_band text NOT NULL, customer_country text NOT NULL);
CREATE TABLE dw.fact_transaction (
  transaction_id int PRIMARY KEY, date_key int NOT NULL REFERENCES dw.dim_date, account_key int NOT NULL REFERENCES dw.dim_account,
  type text NOT NULL CHECK (type IN ('Deposit', 'Withdrawal')), channel text NOT NULL, amount numeric(14,2) NOT NULL CHECK (amount > 0),
  signed_amount numeric(14,2) GENERATED ALWAYS AS (CASE type WHEN 'Deposit' THEN amount ELSE -amount END) STORED);
CREATE INDEX ON dw.fact_transaction (date_key);
CREATE INDEX ON dw.fact_transaction (account_key);
