-- The type column already gives the direction, so a negative withdrawal would raise the balance.
SELECT transaction_id FROM bank_staging.txn WHERE amount <= 0
