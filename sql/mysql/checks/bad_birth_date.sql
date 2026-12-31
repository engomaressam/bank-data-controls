-- Empty, in the future, or an age at joining outside 16 to 105.
SELECT customer_id
FROM bank_staging.customer
WHERE birth_date = ''
   OR TIMESTAMPDIFF(YEAR, CAST(NULLIF(birth_date, '') AS DATE), joined_on) NOT BETWEEN 16 AND 105
