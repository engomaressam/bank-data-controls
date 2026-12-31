-- For comparison only: "the value date is more than ten days from the posting date". Nothing is corrected on this one.
SELECT transaction_id
FROM bank_staging.txn
WHERE NOT DATEDIFF(DATE(posted_at), value_date) BETWEEN 0 AND 10
