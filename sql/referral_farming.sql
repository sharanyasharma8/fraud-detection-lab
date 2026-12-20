-- Hypothesis: a referrer with many new accounts using the same device may be farming incentives.
-- Alternative: family members or people using a shared device may be genuine referrals.
WITH shared_referrals AS (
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
    )
)
SELECT
    r.referrer_user_id,
    COUNT(DISTINCT r.referred_user_id) AS referral_count,
    COUNT(DISTINCT s.referred_user_id) AS shared_device_accounts
FROM referrals r
LEFT JOIN shared_referrals s
  ON s.referrer_user_id = r.referrer_user_id
 AND s.referred_user_id = r.referred_user_id
GROUP BY r.referrer_user_id
HAVING COUNT(DISTINCT r.referred_user_id) >= 5
   AND COUNT(DISTINCT s.referred_user_id) >= 1
ORDER BY shared_device_accounts DESC;
