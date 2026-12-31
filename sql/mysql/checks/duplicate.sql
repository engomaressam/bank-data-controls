-- The same account, type, channel and amount again within 45 seconds.
SELECT transaction_id
FROM (
  SELECT transaction_id, posted_at,
         LAG(posted_at) OVER (PARTITION BY account_no, type, channel, amount ORDER BY posted_at, transaction_id) AS previous
  FROM bank_staging.txn
) t
WHERE TIMESTAMPDIFF(SECOND, previous, posted_at) <= 45
