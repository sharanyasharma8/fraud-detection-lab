from fraudlab.anomaly import FEATURE_KEYS, _matrix, _split_by_time, run_anomaly_baseline
from fraudlab.generator import make_dataset


def test_time_split_has_no_timestamp_overlap():
    data = make_dataset(19)
    from fraudlab.features import build_features

    train, test, cutoff = _split_by_time(build_features(data), 0.4)
    assert max(row["ts"] for row in train) < cutoff
    assert min(row["ts"] for row in test) >= cutoff


def test_feature_matrix_ignores_ids_and_labels():
    row = {
        "txn_id": "one",
        "user_id": 1,
        "txn_type": "upi_transfer",
        "amount": 100,
        "scenario": "fraud",
    }
    other = {
        **row,
        "txn_id": "two",
        "user_id": 999,
        "scenario": "legitimate",
    }
    assert _matrix([row]) == _matrix([other])
    assert "user_id" not in FEATURE_KEYS
    assert "txn_id" not in FEATURE_KEYS
    assert "scenario" not in FEATURE_KEYS


def test_anomaly_baseline_is_repeatable_and_uses_capacity():
    data = make_dataset(19)
    events = {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }
    first = run_anomaly_baseline(
        events, data["labels"], seed=19, review_capacity=30
    )
    second = run_anomaly_baseline(
        events, data["labels"], seed=19, review_capacity=30
    )

    assert first == second
    assert first["labels_used_for_training"] is False
    assert "labels" not in events
    assert first["training"]["end_ts"] < first["test"]["start_ts"]
    assert first["training"]["transactions"] + first["test"]["transactions"] == len(
        data["transactions"]
    )
    assert first["anomaly_model"]["alerts"] == 30
    assert first["rules"]["alerts"] <= 30
    assert "precision_at_capacity" in first["anomaly_model"]
    assert "scenario_recall_at_capacity" in first["anomaly_model"]



def test_anomaly_ranking_does_not_receive_labels():
    data = make_dataset(19)
    events = {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }
    result = run_anomaly_baseline(
        events, [], seed=19, review_capacity=10
    )
    assert result["test"]["fraud_transactions"] == 0
    assert result["anomaly_model"]["alerts"] == 10
