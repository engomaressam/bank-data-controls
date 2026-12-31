SELECT t.transaction_id
FROM bank_staging.txn t
LEFT JOIN bank_staging.account a USING (account_no)
WHERE a.account_no IS NULL
