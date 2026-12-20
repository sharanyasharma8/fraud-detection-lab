from fraudlab.features import build_features


def test_later_events_do_not_change_past_features():
    data = {
        "auth_events": [
            {"ts": 100, "user_id": 1, "device_id": "old", "event_type": "login_ok"},
        ],
        "beneficiaries": [
            {"user_id": 1, "payee_key": "p1", "added_ts": 90},
        ],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "one", "ts": 200, "user_id": 1, "txn_type": "pay",
                "amount": 100, "device_id": "old", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    before = build_features(data)[0]
    data["auth_events"].append({
        "ts": 300, "user_id": 1, "device_id": "new", "event_type": "login_failed",
    })
    data["beneficiaries"].append({
        "user_id": 1, "payee_key": "p2", "added_ts": 250,
    })
    data["transactions"].append({
        "txn_id": "two", "ts": 400, "user_id": 1, "txn_type": "pay",
        "amount": 900, "device_id": "new", "payee_key": "p2",
        "counterparty_user_id": None, "ref_txn_id": None,
    })
    after = build_features(data)[0]
    assert before == after


def test_new_device_and_recent_credential_change_are_detected():
    data = {
        "auth_events": [
            {"ts": 100, "user_id": 1, "device_id": "old", "event_type": "login_ok"},
            {"ts": 200, "user_id": 1, "device_id": "new", "event_type": "login_ok"},
            {"ts": 220, "user_id": 1, "device_id": "new", "event_type": "credential_change"},
        ],
        "beneficiaries": [
            {"user_id": 1, "payee_key": "p1", "added_ts": 210},
        ],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "one", "ts": 300, "user_id": 1, "txn_type": "upi_transfer",
                "amount": 500, "device_id": "new", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    row = build_features(data)[0]
    assert row["new_device_recent"] is True
    assert row["cred_change_6h"] is True
    assert row["new_payee_24h"] is True


def test_inbound_and_outbound_are_point_in_time():
    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "in", "ts": 100, "user_id": 2, "txn_type": "upi_transfer",
                "amount": 1000, "device_id": "d2", "payee_key": "mule",
                "counterparty_user_id": 1, "ref_txn_id": None,
            },
            {
                "txn_id": "out", "ts": 200, "user_id": 1, "txn_type": "upi_transfer",
                "amount": 900, "device_id": "d1", "payee_key": "cashout",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    rows = build_features(data)
    assert rows[1]["inbound_30m"] == 1000
    assert rows[1]["pass_through_ratio"] == 0.9



def test_shared_family_device_is_not_flagged():
    from fraudlab.policy import apply_policy
    from fraudlab.rules import score_transaction

    data = {
        "auth_events": [
            {"ts": 100, "user_id": 1, "device_id": "family", "event_type": "login_ok"},
            {"ts": 110, "user_id": 2, "device_id": "family", "event_type": "login_ok"},
        ],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "one", "ts": 200, "user_id": 1, "txn_type": "pay",
                "amount": 300, "device_id": "family", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    feature = build_features(data)[0]
    result = apply_policy(score_transaction(feature))
    assert feature["shared_device_users"] == 2
    assert result["decision"] == "allow"



def test_referral_cluster_signal_reaches_referred_account():
    from fraudlab.rules import score_transaction

    referrals = [
        {
            "referral_id": f"r{index}",
            "referrer_user_id": 1,
            "referred_user_id": index + 10,
            "ts": 100 + index * 60,
        }
        for index in range(5)
    ]
    data = {
        "auth_events": [
            {"ts": 50, "user_id": 1, "device_id": "referrer", "event_type": "login_ok"},
            {"ts": 600, "user_id": 14, "device_id": "referred", "event_type": "login_ok"},
        ],
        "beneficiaries": [],
        "referrals": referrals,
        "transactions": [
            {
                "txn_id": "one", "ts": 700, "user_id": 14, "txn_type": "pay",
                "amount": 20, "device_id": "referred", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    feature = build_features(data)[0]
    assert feature["referral_cluster_24h"] == 5
    assert "REFERRAL_CLUSTER" in score_transaction(feature)["reasons"]


def test_rewarded_payment_reversal_is_detected():
    from fraudlab.policy import apply_policy
    from fraudlab.rules import score_transaction

    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "payment", "ts": 100, "user_id": 1, "txn_type": "pay",
                "amount": 500, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
            {
                "txn_id": "reward", "ts": 110, "user_id": 1, "txn_type": "reward_credit",
                "amount": 5, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": "payment",
            },
            {
                "txn_id": "reversal", "ts": 120, "user_id": 1, "txn_type": "reversal",
                "amount": 500, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": "payment",
            },
        ],
    }
    features = build_features(data)
    reversal = features[-1]
    assert reversal["rewarded_payment_reversed"] is True
    result = apply_policy(score_transaction(reversal))
    assert result["decision"] == "hold"



def test_same_timestamp_transactions_do_not_share_features():
    data = {
        "auth_events": [
            {"ts": 100, "user_id": 1, "device_id": "new", "event_type": "login_ok"},
        ],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "a", "ts": 100, "user_id": 1, "txn_type": "pay",
                "amount": 100, "device_id": "new", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
            {
                "txn_id": "b", "ts": 100, "user_id": 1, "txn_type": "pay",
                "amount": 10_000, "device_id": "new", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
        ],
    }
    rows = build_features(data)
    assert rows[0]["amount_ratio"] == 1.0
    assert rows[1]["amount_ratio"] == 1.0
    assert rows[1]["velocity_1h"] == 1
    assert rows[1]["new_device_recent"] is False


def test_same_timestamp_reward_does_not_precede_reversal():
    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "payment", "ts": 100, "user_id": 1, "txn_type": "pay",
                "amount": 500, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": None,
            },
            {
                "txn_id": "a_reward", "ts": 120, "user_id": 1, "txn_type": "reward_credit",
                "amount": 5, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": "payment",
            },
            {
                "txn_id": "z_reversal", "ts": 120, "user_id": 1, "txn_type": "reversal",
                "amount": 500, "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None, "ref_txn_id": "payment",
            },
        ],
    }
    rows = build_features(data)
    assert rows[-1]["rewarded_payment_reversed"] is False
