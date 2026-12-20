-- Hypothesis: rewards credited before a payment reversal may indicate settlement-timing abuse.
-- Alternative: a merchant or payment issue may cause repeated genuine reversals.
WITH payments AS (
    SELECT txn_id, user_id, amount
    FROM transactions
    WHERE txn_type IN ('pay', 'upi_transfer', 'bill_pay')
),
reversed AS (
    SELECT
        p.user_id,
        p.txn_id,
        MIN(r.ts) AS reversal_ts
    FROM payments p
    JOIN transactions r ON r.ref_txn_id = p.txn_id
    WHERE r.txn_type = 'reversal'
    GROUP BY p.user_id, p.txn_id
),
reward_by_payment AS (
    SELECT ref_txn_id, SUM(amount) AS reward_amount
    FROM transactions
    WHERE txn_type = 'reward_credit'
    GROUP BY ref_txn_id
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
    SELECT
        r.user_id,
        SUM(w.reward_amount) AS rewards_before_reversal
    FROM reversed r
    JOIN transactions reward
      ON reward.ref_txn_id = r.txn_id
     AND reward.txn_type = 'reward_credit'
     AND reward.ts < r.reversal_ts
    JOIN reward_by_payment w ON w.ref_txn_id = r.txn_id
    GROUP BY r.user_id
)
SELECT
    s.user_id,
    s.payment_count,
    s.reversed_count,
    ROUND(1.0 * s.reversed_count / s.payment_count, 3) AS reversal_ratio,
    COALESCE(w.rewards_before_reversal, 0) AS rewards_before_reversal
FROM payment_stats s
LEFT JOIN reward_stats w ON w.user_id = s.user_id
WHERE s.payment_count >= 5
  AND 1.0 * s.reversed_count / s.payment_count >= 0.4
ORDER BY reversal_ratio DESC;
