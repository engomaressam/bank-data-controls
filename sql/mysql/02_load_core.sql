-- Two kinds of error have one certain correction (the sign, the swapped date): those rows are corrected and marked.
-- The others need a person: they go to bank_core.held and stay out of every total until somebody decides.
INSERT INTO bank_core.branch SELECT branch_code, branch_name, country FROM bank_staging.branch;

INSERT INTO bank_core.customer (customer_id, branch_code, country, joined_on, birth_year)
SELECT c.customer_id, c.branch_code, c.country, c.joined_on,
       IF(f.record_id IS NULL, CAST(LEFT(c.birth_date, 4) AS UNSIGNED), NULL)
FROM bank_staging.customer c
LEFT JOIN bank_staging.flag f ON f.check_name = 'bad_birth_date' AND f.record_id = c.customer_id;

INSERT INTO bank_core.account SELECT account_no, customer_id, account_type, opened_on, opening_balance FROM bank_staging.account;

INSERT INTO bank_core.held
SELECT t.transaction_id, GROUP_CONCAT(f.check_name ORDER BY f.check_name), t.account_no, t.posted_at, t.value_date, t.type,
       t.channel, t.amount
FROM bank_staging.txn t
JOIN bank_staging.flag f ON f.record_id = t.transaction_id AND f.check_name IN ('duplicate', 'scale', 'orphan_account')
GROUP BY t.transaction_id;

INSERT INTO bank_core.txn
SELECT t.transaction_id, t.account_no, t.posted_at,
       IF(d.record_id IS NULL, t.value_date,
          STR_TO_DATE(CONCAT(YEAR(t.value_date), '-', DAY(t.value_date), '-', MONTH(t.value_date)), '%Y-%c-%e')),
       t.type, t.channel, ABS(t.amount),
       CASE WHEN d.record_id IS NOT NULL THEN 'swapped_date' WHEN n.record_id IS NOT NULL THEN 'negative_amount' END
FROM bank_staging.txn t
LEFT JOIN bank_staging.flag d ON d.check_name = 'swapped_date' AND d.record_id = t.transaction_id
LEFT JOIN bank_staging.flag n ON n.check_name = 'negative_amount' AND n.record_id = t.transaction_id
LEFT JOIN bank_core.held h ON h.transaction_id = t.transaction_id
WHERE h.transaction_id IS NULL;
