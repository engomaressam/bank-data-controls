-- Day and month the wrong way round. A strange date alone proves nothing (real corrections are valued weeks back),
-- so the date is only flagged when swapping it lands within ten days before the posting date.
SELECT transaction_id
FROM bank_staging.txn
WHERE DAY(value_date) <= 12
  AND DAY(value_date) <> MONTH(value_date)
  AND NOT DATEDIFF(DATE(posted_at), value_date) BETWEEN 0 AND 10
  AND DATEDIFF(DATE(posted_at),
               STR_TO_DATE(CONCAT(YEAR(value_date), '-', DAY(value_date), '-', MONTH(value_date)), '%Y-%c-%e')) BETWEEN 0 AND 10
