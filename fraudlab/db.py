import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    signup_ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_events (
    ts INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    device_id TEXT,
    event_type TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiaries (
    user_id INTEGER NOT NULL,
    payee_key TEXT NOT NULL,
    added_ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
    txn_id TEXT PRIMARY KEY,
    ts INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    product TEXT NOT NULL,
    txn_type TEXT NOT NULL,
    amount REAL NOT NULL,
    device_id TEXT,
    payee_key TEXT,
    counterparty_user_id INTEGER,
    ref_txn_id TEXT,
    referral_id TEXT
);
CREATE TABLE IF NOT EXISTS referrals (
    referral_id TEXT PRIMARY KEY,
    referrer_user_id INTEGER NOT NULL,
    referred_user_id INTEGER NOT NULL,
    ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS labels (
    txn_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    scenario TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auth_user_ts ON auth_events(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_auth_device ON auth_events(device_id);
CREATE INDEX IF NOT EXISTS idx_auth_device_ts ON auth_events(device_id, ts);
CREATE INDEX IF NOT EXISTS idx_beneficiary_user_payee ON beneficiaries(user_id, payee_key);
CREATE INDEX IF NOT EXISTS idx_transactions_user_ts ON transactions(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_transactions_counterparty_ts ON transactions(counterparty_user_id, ts);
CREATE INDEX IF NOT EXISTS idx_transactions_payee_ts ON transactions(user_id, payee_key, ts);
CREATE INDEX IF NOT EXISTS idx_transactions_ref_txn ON transactions(ref_txn_id);
CREATE INDEX IF NOT EXISTS idx_referrals_referrer_ts ON referrals(referrer_user_id, ts);
"""


def connect(path=":memory:"):
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def load_data(connection, data):
    for table in ("labels", "referrals", "transactions", "beneficiaries",
                  "auth_events", "users"):
        connection.execute(f"DELETE FROM {table}")

    connection.executemany(
        "INSERT INTO users(user_id, signup_ts) VALUES (?, ?)",
        [(row["user_id"], row["signup_ts"]) for row in data["users"]],
    )
    connection.executemany(
        "INSERT INTO auth_events(ts, user_id, device_id, event_type) VALUES (?, ?, ?, ?)",
        [(row["ts"], row["user_id"], row["device_id"], row["event_type"])
         for row in data["auth_events"]],
    )
    connection.executemany(
        "INSERT INTO beneficiaries(user_id, payee_key, added_ts) VALUES (?, ?, ?)",
        [(row["user_id"], row["payee_key"], row["added_ts"])
         for row in data["beneficiaries"]],
    )
    connection.executemany(
        """INSERT INTO transactions(
            txn_id, ts, user_id, product, txn_type, amount, device_id,
            payee_key, counterparty_user_id, ref_txn_id, referral_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [(row["txn_id"], row["ts"], row["user_id"], row["product"],
          row["txn_type"], row["amount"], row["device_id"], row["payee_key"],
          row["counterparty_user_id"], row["ref_txn_id"], row["referral_id"])
         for row in data["transactions"]],
    )
    connection.executemany(
        """INSERT INTO referrals(
            referral_id, referrer_user_id, referred_user_id, ts
        ) VALUES (?, ?, ?, ?)""",
        [(row["referral_id"], row["referrer_user_id"],
          row["referred_user_id"], row["ts"]) for row in data["referrals"]],
    )
    connection.executemany(
        "INSERT INTO labels(txn_id, user_id, scenario) VALUES (?, ?, ?)",
        [(row["txn_id"], row["user_id"], row["scenario"])
         for row in data["labels"]],
    )
    connection.commit()
