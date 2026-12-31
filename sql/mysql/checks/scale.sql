-- A lost decimal point multiplies an amount by 100. Each amount is compared with the account's own other transactions:
-- more than four standard deviations, and more than 20 times the usual amount, on a log scale.
WITH per_account AS (
  SELECT account_no, COUNT(*) AS n, SUM(LN(ABS(amount))) AS s, SUM(POW(LN(ABS(amount)), 2)) AS ss
  FROM bank_staging.txn
  GROUP BY account_no
), leave_one_out AS (
  SELECT t.transaction_id, LN(ABS(t.amount)) AS x,
         (p.s - LN(ABS(t.amount))) / (p.n - 1) AS mean_others,
         (p.ss - POW(LN(ABS(t.amount)), 2)) / (p.n - 1) AS square_others
  FROM bank_staging.txn t
  JOIN per_account p USING (account_no)
  WHERE p.n >= 8
)
SELECT transaction_id
FROM leave_one_out
WHERE x - mean_others > LN(20)
  AND x - mean_others > 4 * SQRT(GREATEST(square_others - POW(mean_others, 2), 0.01))
