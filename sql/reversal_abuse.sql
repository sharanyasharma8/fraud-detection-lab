-- Hypothesis: repeated reversals after rewards are credited may exploit settlement timing.
-- Alternative: a merchant or payment issue may cause repeated genuine reversals.
WITH payments AS (
    SELECT txn_id, user_id, amount
    FROM transactions
    WHERE txn_type IN ('pay', 'upi_transfer', 'bill_pay')
),
reversed AS (
    SELECT p.user_id, p.txn_id
    FROM payments p
    JOIN transactions r ON r.ref_txn_id = p.txn_id
    WHERE r.txn_type = 'reversal'
),
payment_stats AS (
    SELECT
        p.user_id,
        COUNT(*) AS payment_count,
        COUNT(r.txn_id) AS reversed_count
    FROM payments p
    LEFT JOIN reversed r ON r.txn_id = p.txn_id
    GROUP BY p.user_id
),
reward_stats AS (
    SELECT p.user_id, SUM(w.amount) AS rewards_on_reversed
    FROM payments p
    JOIN reversed r ON r.txn_id = p.txn_id
    JOIN transactions w ON w.ref_txn_id = p.txn_id
    WHERE w.txn_type = 'reward_credit'
    GROUP BY p.user_id
)
SELECT
    s.user_id,
    s.payment_count,
    s.reversed_count,
    ROUND(1.0 * s.reversed_count / s.payment_count, 3) AS reversal_ratio,
    COALESCE(w.rewards_on_reversed, 0) AS rewards_on_reversed
FROM payment_stats s
LEFT JOIN reward_stats w ON w.user_id = s.user_id
WHERE s.payment_count >= 5
  AND 1.0 * s.reversed_count / s.payment_count >= 0.4
ORDER BY reversal_ratio DESC;
