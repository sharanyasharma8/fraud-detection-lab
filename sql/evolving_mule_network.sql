-- Hypothesis: a short chain of transfers across several accounts may indicate a coordinated mule ring.
-- Alternative: legitimate marketplaces or multi-party payments can also produce transfer chains.
WITH transfer_edges AS (
    SELECT
        txn_id,
        ts,
        user_id AS sender,
        counterparty_user_id AS recipient,
        amount
    FROM transactions
    WHERE txn_type IN ('pay', 'upi_transfer', 'bill_pay')
      AND counterparty_user_id IS NOT NULL
),
paths AS (
    SELECT
        a.sender AS first_account,
        a.recipient AS second_account,
        b.recipient AS third_account,
        c.recipient AS fourth_account,
        a.txn_id AS first_txn,
        b.txn_id AS second_txn,
        c.txn_id AS third_txn,
        a.ts AS first_ts,
        c.ts AS last_ts,
        a.amount + b.amount + c.amount AS total_amount
    FROM transfer_edges a
    JOIN transfer_edges b
      ON b.sender = a.recipient
     AND b.ts > a.ts
     AND b.ts <= a.ts + 1800
    JOIN transfer_edges c
      ON c.sender = b.recipient
     AND c.ts > b.ts
     AND c.ts <= a.ts + 1800
    WHERE a.sender <> a.recipient
      AND a.sender <> b.recipient
      AND a.sender <> c.recipient
      AND a.recipient <> b.recipient
      AND a.recipient <> c.recipient
      AND b.recipient <> c.recipient
)
SELECT
    first_account,
    second_account,
    third_account,
    fourth_account,
    first_txn,
    second_txn,
    third_txn,
    first_ts,
    last_ts,
    CAST((last_ts - first_ts) / 60 AS INTEGER) AS minutes_to_complete,
    ROUND(total_amount, 2) AS total_amount
FROM paths
ORDER BY minutes_to_complete, first_ts;
