-- Hypothesis: a new device followed by a credential change and payment may indicate account takeover.
-- Alternative: a legitimate device replacement and password reset may create the same sequence.
WITH new_devices AS (
    SELECT a.user_id, a.device_id, MIN(a.ts) AS first_seen
    FROM auth_events a
    WHERE a.event_type = 'login_ok'
      AND EXISTS (
          SELECT 1
          FROM auth_events old
          WHERE old.user_id = a.user_id
            AND old.device_id <> a.device_id
            AND old.event_type = 'login_ok'
            AND old.ts < a.ts
      )
    GROUP BY a.user_id, a.device_id
)
SELECT
    nd.user_id,
    nd.device_id,
    nd.first_seen,
    c.ts AS credential_change_ts,
    t.txn_id,
    t.ts AS payment_ts,
    t.amount,
    CAST((t.ts - nd.first_seen) / 60 AS INTEGER) AS minutes_to_payment,
    (
        SELECT COUNT(*)
        FROM auth_events failed
        WHERE failed.user_id = nd.user_id
          AND failed.event_type = 'login_failed'
          AND failed.ts BETWEEN nd.first_seen - 86400 AND nd.first_seen
    ) AS failed_logins
FROM new_devices nd
JOIN auth_events c
  ON c.user_id = nd.user_id
 AND c.event_type = 'credential_change'
 AND c.ts BETWEEN nd.first_seen AND nd.first_seen + 3600
JOIN transactions t
  ON t.user_id = nd.user_id
 AND t.device_id = nd.device_id
 AND t.txn_type IN ('pay', 'upi_transfer', 'bill_pay')
 AND t.ts BETWEEN c.ts AND c.ts + 3600
ORDER BY t.ts;
