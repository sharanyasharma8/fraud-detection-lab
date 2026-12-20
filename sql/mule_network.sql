-- Hypothesis: accounts that quickly forward incoming funds and share a device may be coordinated mules.
-- Alternative: families or small businesses can share devices and move funds frequently.
WITH outgoing_windows AS (
    SELECT
        t.user_id,
        t.txn_id,
        t.ts,
        t.device_id,
        COALESCE((
            SELECT SUM(i.amount)
            FROM transactions i
            WHERE i.counterparty_user_id = t.user_id
              AND i.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
              AND i.ts >= t.ts - 1800
              AND i.ts < t.ts
        ), 0) AS inbound_amount,
        COALESCE((
            SELECT SUM(o.amount)
            FROM transactions o
            WHERE o.user_id = t.user_id
              AND o.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
              AND o.ts >= t.ts - 1800
              AND o.ts < t.ts
        ), 0) + t.amount AS outbound_amount,
        (
            SELECT COUNT(DISTINCT a.user_id)
            FROM auth_events a
            WHERE a.device_id = t.device_id
              AND a.event_type = 'login_ok'
              AND a.ts < t.ts
        ) AS shared_device_users
    FROM transactions t
    WHERE t.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
)
SELECT
    user_id,
    txn_id,
    inbound_amount,
    outbound_amount,
    ROUND(outbound_amount / NULLIF(inbound_amount, 0), 3) AS pass_through_ratio,
    shared_device_users
FROM outgoing_windows
WHERE inbound_amount > 0
  AND outbound_amount / NULLIF(inbound_amount, 0) >= 0.7
  AND shared_device_users >= 4
ORDER BY pass_through_ratio DESC;
