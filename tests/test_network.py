from fraudlab.network import build_network_features
from fraudlab.rules import score_transaction


def test_transfer_chain_is_detected_from_prior_events():
    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "one", "ts": 100, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 100,
                "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "two", "ts": 200, "user_id": 2,
                "txn_type": "upi_transfer", "amount": 50,
                "device_id": "d2", "payee_key": "p2",
                "counterparty_user_id": 3,
            },
            {
                "txn_id": "three", "ts": 300, "user_id": 3,
                "txn_type": "upi_transfer", "amount": 25,
                "device_id": "d3", "payee_key": "p3",
                "counterparty_user_id": 4,
            },
            {
                "txn_id": "four", "ts": 400, "user_id": 4,
                "txn_type": "upi_transfer", "amount": 12,
                "device_id": "d4", "payee_key": "p4",
                "counterparty_user_id": 5,
            },
        ],
    }
    features = build_network_features(data)
    assert features["one"]["network_component_size"] == 1
    assert features["two"]["network_component_size"] == 2
    assert features["two"]["network_transfer_links_30m"] == 1
    assert features["three"]["network_component_size"] == 3
    assert features["three"]["network_transfer_links_30m"] == 2
    assert features["four"]["network_component_size"] == 4
    assert features["four"]["network_transfer_links_30m"] == 3
    assert "COORDINATED_NETWORK" in score_transaction({
        "txn_id": "four",
        "txn_type": "upi_transfer",
        "network_component_size": features["four"]["network_component_size"],
        "network_transfer_links_30m": features["four"]["network_transfer_links_30m"],
        "pass_through_ratio": 0.55,
    })["reasons"]


def test_same_timestamp_and_future_edges_are_not_used():
    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "current", "ts": 100, "user_id": 3,
                "txn_type": "upi_transfer", "amount": 25,
                "device_id": "d3", "payee_key": "p3",
                "counterparty_user_id": 4,
            },
            {
                "txn_id": "same", "ts": 100, "user_id": 2,
                "txn_type": "upi_transfer", "amount": 50,
                "device_id": "d2", "payee_key": "p2",
                "counterparty_user_id": 3,
            },
            {
                "txn_id": "future", "ts": 200, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 100,
                "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
        ],
    }
    features = build_network_features(data)
    assert features["current"]["network_component_size"] == 1
    assert features["current"]["network_transfer_links_30m"] == 0


def test_old_transfer_links_expire():
    data = {
        "auth_events": [],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "old", "ts": 100, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 100,
                "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "later", "ts": 1901, "user_id": 2,
                "txn_type": "upi_transfer", "amount": 50,
                "device_id": "d2", "payee_key": "p2",
                "counterparty_user_id": 3,
            },
        ],
    }
    features = build_network_features(data)
    assert features["later"]["network_component_size"] == 1
    assert features["later"]["network_transfer_links_30m"] == 0



def test_repeated_transfers_between_two_accounts_are_one_link():
    data = {
        "auth_events": [
            {"ts": 10, "user_id": 1, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 10, "user_id": 2, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 10, "user_id": 3, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 10, "user_id": 4, "device_id": "shared", "event_type": "login_ok"},
        ],
        "beneficiaries": [],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "one", "ts": 100, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 10,
                "device_id": "shared", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "two", "ts": 200, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 10,
                "device_id": "shared", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "three", "ts": 300, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 10,
                "device_id": "shared", "payee_key": "p1",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "current", "ts": 400, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 10,
                "device_id": "shared", "payee_key": "p1",
                "counterparty_user_id": None,
            },
        ],
    }
    features = build_network_features(data)
    assert features["current"]["network_component_size"] == 4
    assert features["current"]["network_transfer_links_30m"] == 1
    result = score_transaction({
        "txn_id": "current",
        "txn_type": "upi_transfer",
        "network_component_size": features["current"]["network_component_size"],
        "network_transfer_links_30m": features["current"]["network_transfer_links_30m"],
        "pass_through_ratio": 0.55,
    })
    assert "COORDINATED_NETWORK" not in result["reasons"]
