-- Hypothesis: repeated payments to a recently added payee may indicate account misuse.
-- Alternative: several genuine payments to a new person or merchant can form a short burst.
SELECT
    b.user_id,
    b.payee_key,
    b.added_ts,
    COUNT(t.txn_id) AS transfer_count,
    ROUND(SUM(t.amount), 2) AS total_amount,
    MIN(t.ts) AS first_transfer_ts,
    MAX(t.ts) AS last_transfer_ts
FROM beneficiaries b
JOIN transactions t
  ON t.user_id = b.user_id
 AND t.payee_key = b.payee_key
 AND t.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
 AND t.ts BETWEEN b.added_ts AND b.added_ts + 3600
GROUP BY b.user_id, b.payee_key, b.added_ts
HAVING COUNT(t.txn_id) >= 4
ORDER BY transfer_count DESC, total_amount DESC;
