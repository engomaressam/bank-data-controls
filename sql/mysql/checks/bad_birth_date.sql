-- Not a date at all, or an age at joining outside 16 to 105 (which includes births in the future).
-- CAST(NULLIF(birth_date, '') AS DATE) would look tidier, but MySQL 8.4 turns every date into NULL there, with only a warning.
SELECT customer_id
FROM bank_staging.customer
WHERE birth_date NOT REGEXP '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
   OR TIMESTAMPDIFF(YEAR, CAST(birth_date AS DATE), joined_on) NOT BETWEEN 16 AND 105
