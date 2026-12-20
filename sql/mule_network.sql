-- Hypothesis: accounts that rapidly forward incoming funds and share a device may be coordinated mules.
-- Alternative: families or small businesses can share devices and move funds frequently.
WITH outgoing_windows AS (
    SELECT
        t.user_id,
        t.txn_id,
        t.ts,
        t.device_id,
        (
            SELECT SUM(i.amount)
            FROM transactions i
            WHERE i.counterparty_user_id = t.user_id
              AND i.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
              AND i.ts BETWEEN t.ts - 1800 AND t.ts
        ) AS inbound_amount,
        (
            SELECT SUM(o.amount)
            FROM transactions o
            WHERE o.user_id = t.user_id
              AND o.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
              AND o.ts BETWEEN t.ts - 1800 AND t.ts
        ) AS outbound_amount
    FROM transactions t
    WHERE t.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
),
shared_devices AS (
    SELECT device_id, COUNT(DISTINCT user_id) AS user_count
    FROM auth_events
    WHERE event_type = 'login_ok'
    GROUP BY device_id
    HAVING COUNT(DISTINCT user_id) >= 4
)
SELECT DISTINCT
    w.user_id,
    w.txn_id,
    w.inbound_amount,
    w.outbound_amount,
    ROUND(w.outbound_amount / NULLIF(w.inbound_amount, 0), 3) AS pass_through_ratio,
    sd.user_count AS shared_device_users
FROM outgoing_windows w
JOIN shared_devices sd ON sd.device_id = w.device_id
WHERE w.inbound_amount > 0
  AND w.outbound_amount / NULLIF(w.inbound_amount, 0) >= 0.7
ORDER BY pass_through_ratio DESC;
