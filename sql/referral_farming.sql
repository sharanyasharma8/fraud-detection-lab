-- Hypothesis: a burst of referrals sharing devices within two hours may indicate incentive farming.
-- Alternative: families or people using a shared device may be genuine referrals.
WITH referral_windows AS (
    SELECT
        r.referrer_user_id,
        r.referred_user_id,
        r.ts,
        (
            SELECT COUNT(*)
            FROM referrals recent
            WHERE recent.referrer_user_id = r.referrer_user_id
              AND recent.ts BETWEEN r.ts - 7200 AND r.ts
        ) AS referrals_2h
    FROM referrals r
),
shared_referrals AS (
    SELECT r.referrer_user_id, r.referred_user_id
    FROM referrals r
    WHERE EXISTS (
        SELECT 1
        FROM auth_events referred
        JOIN auth_events referrer
          ON referrer.device_id = referred.device_id
         AND referrer.user_id = r.referrer_user_id
        WHERE referred.user_id = r.referred_user_id
          AND referred.event_type = 'login_ok'
          AND referrer.event_type = 'login_ok'
          AND referred.ts >= r.ts
          AND referred.ts <= r.ts + 7200
    )
)
SELECT
    w.referrer_user_id,
    MAX(w.referrals_2h) AS referrals_2h,
    COUNT(DISTINCT s.referred_user_id) AS shared_device_accounts
FROM referral_windows w
JOIN shared_referrals s
  ON s.referrer_user_id = w.referrer_user_id
 AND s.referred_user_id = w.referred_user_id
WHERE w.referrals_2h >= 5
GROUP BY w.referrer_user_id
ORDER BY shared_device_accounts DESC;
