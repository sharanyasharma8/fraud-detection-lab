import pytest

from fraudlab.policy import decision_for
from fraudlab.rules import score_transaction


def base_features():
    return {
        "txn_id": "one",
        "txn_type": "upi_transfer",
        "new_device_recent": False,
        "amount_ratio": 1,
        "failed_logins_24h": 0,
        "cred_change_6h": False,
        "new_payee_24h": False,
        "velocity_1h": 1,
        "shared_device_users": 1,
        "pass_through_ratio": 0,
        "reversal_ratio": 0,
        "referrals_24h": 0,
        "referral_cluster_24h": 0,
        "referred_shares_device_with_referrer": False,
        "rewarded_payment_reversed": False,
        "network_component_size": 1,
        "network_transfer_links_30m": 0,
    }


@pytest.mark.parametrize("updates,reason", [
    ({"new_device_recent": True}, "NEW_DEVICE"),
    ({"amount_ratio": 3.1}, "HIGH_AMOUNT"),
    ({"failed_logins_24h": 3}, "FAILED_LOGINS"),
    ({"cred_change_6h": True}, "CRED_CHANGE"),
    ({"new_payee_24h": True}, "NEW_PAYEE"),
    ({"new_device_recent": True, "cred_change_6h": True}, "ATO_SEQUENCE"),
    ({"new_payee_24h": True, "velocity_1h": 4}, "PAYEE_VELOCITY"),
    ({"shared_device_users": 4}, "SHARED_DEVICE"),
    ({"pass_through_ratio": 0.7}, "PASS_THROUGH"),
    ({"reversal_ratio": 0.4}, "REVERSAL_RATIO"),
    ({"referrals_24h": 5}, "REFERRAL_CLUSTER"),
    ({"referred_shares_device_with_referrer": True}, "REFERRAL_CLUSTER"),
    ({"referral_cluster_24h": 5}, "REFERRAL_CLUSTER"),
    ({"rewarded_payment_reversed": True}, "REWARDED_REVERSAL"),
    ({
        "network_component_size": 4,
        "network_transfer_links_30m": 3,
        "pass_through_ratio": 0.55,
    }, "COORDINATED_NETWORK"),
])
def test_rule_fires(updates, reason):
    features = base_features()
    features.update(updates)
    assert reason in score_transaction(features)["reasons"]


@pytest.mark.parametrize("updates,reason", [
    ({"new_device_recent": False}, "NEW_DEVICE"),
    ({"amount_ratio": 2.99}, "HIGH_AMOUNT"),
    ({"failed_logins_24h": 2}, "FAILED_LOGINS"),
    ({"cred_change_6h": False}, "CRED_CHANGE"),
    ({"new_payee_24h": False}, "NEW_PAYEE"),
    ({"new_device_recent": True, "cred_change_6h": False}, "ATO_SEQUENCE"),
    ({"new_payee_24h": True, "velocity_1h": 3}, "PAYEE_VELOCITY"),
    ({"shared_device_users": 3}, "SHARED_DEVICE"),
    ({"pass_through_ratio": 0.699}, "PASS_THROUGH"),
    ({"reversal_ratio": 0.399}, "REVERSAL_RATIO"),
    ({"referrals_24h": 4}, "REFERRAL_CLUSTER"),
    ({"referral_cluster_24h": 4}, "REFERRAL_CLUSTER"),
    ({"rewarded_payment_reversed": False}, "REWARDED_REVERSAL"),
    ({
        "network_component_size": 4,
        "network_transfer_links_30m": 3,
        "pass_through_ratio": 0.249,
    }, "COORDINATED_NETWORK"),
    ({
        "network_component_size": 4,
        "network_transfer_links_30m": 3,
        "pass_through_ratio": 0.7,
    }, "COORDINATED_NETWORK"),
])
def test_rule_stays_silent_below_threshold(updates, reason):
    features = base_features()
    features.update(updates)
    assert reason not in score_transaction(features)["reasons"]


def test_known_device_password_reset_stays_below_review():
    features = base_features()
    features.update({"failed_logins_24h": 3, "cred_change_6h": True})
    assert score_transaction(features)["score"] == 25


@pytest.mark.parametrize("score,decision", [
    (0, "allow"),
    (29, "allow"),
    (30, "review"),
    (59, "review"),
    (60, "hold"),
    (79, "hold"),
    (80, "block"),
    (100, "block"),
])
def test_policy_boundaries(score, decision):
    assert decision_for(score) == decision


def test_rules_do_not_use_evaluation_labels():
    from pathlib import Path

    source = Path("fraudlab/rules.py").read_text(encoding="utf-8").lower()
    assert "labels" not in source
    for path in Path("sql").glob("*.sql"):
        assert "labels" not in path.read_text(encoding="utf-8").lower()


def test_rule_versions_separate_network_detection():
    features = base_features()
    features.update({
        "network_component_size": 4,
        "network_transfer_links_30m": 3,
        "pass_through_ratio": 0.55,
    })

    old = score_transaction(features, version="v1")
    current = score_transaction(features, version="v2")

    assert "COORDINATED_NETWORK" not in old["reasons"]
    assert "COORDINATED_NETWORK" in current["reasons"]
    assert old["rule_version"] == "v1"
    assert current["rule_version"] == "v2"


def test_unknown_rule_version_is_rejected():
    with pytest.raises(ValueError, match="Unknown rule version"):
        score_transaction(base_features(), version="v3")
