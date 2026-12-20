import pytest

from fraudlab.anomaly import (
    FEATURE_KEYS,
    _matrix,
    _split_by_time,
    run_anomaly_baseline,
)
from fraudlab.generator import make_dataset


def _event_bundle(data):
    return {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }


def test_time_split_has_no_timestamp_overlap():
    data = make_dataset(19)
    from fraudlab.features import build_features

    train, test, cutoff = _split_by_time(build_features(data), 0.4)
    assert max(row["ts"] for row in train) < cutoff
    assert min(row["ts"] for row in test) >= cutoff


def test_time_split_keeps_equal_timestamps_together():
    rows = [
        {"ts": 1, "txn_id": "one"},
        {"ts": 2, "txn_id": "two"},
        {"ts": 2, "txn_id": "three"},
        {"ts": 2, "txn_id": "four"},
        {"ts": 3, "txn_id": "five"},
        {"ts": 4, "txn_id": "six"},
    ]
    train, test, cutoff = _split_by_time(rows, 0.5)

    assert cutoff == 2
    assert {row["ts"] for row in train} == {1}
    assert {row["ts"] for row in test} == {2, 3, 4}
    assert len(train) + len(test) == len(rows)


def test_time_split_rejects_invalid_shares():
    rows = [{"ts": 1, "txn_id": "one"}, {"ts": 2, "txn_id": "two"}]
    for value in (0, 1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="finite number"):
            _split_by_time(rows, value)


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


def test_feature_matrix_rejects_non_finite_values():
    with pytest.raises(ValueError, match="must be finite"):
        _matrix([{"txn_type": "pay", "amount": float("nan")}])


def test_anomaly_baseline_is_repeatable_and_uses_capacity():
    data = make_dataset(19)
    events = _event_bundle(data)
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
    assert 0 < first["actual_train_share"] < 1
    assert first["anomaly_model"]["alerts"] == 30
    assert first["rules"]["alerts"] <= 30
    assert "precision_at_capacity" in first["anomaly_model"]
    assert "scenario_recall_at_capacity" in first["anomaly_model"]


def test_anomaly_ranking_does_not_require_labels():
    data = make_dataset(19)
    result = run_anomaly_baseline(
        _event_bundle(data), [], seed=19, review_capacity=10
    )
    assert result["test"]["fraud_transactions"] == 0
    assert result["anomaly_model"]["alerts"] == 10


def test_event_bundle_rejects_embedded_labels():
    data = make_dataset(19)
    events = _event_bundle(data)
    events["labels"] = data["labels"]

    with pytest.raises(ValueError, match="separate"):
        run_anomaly_baseline(events, [], seed=19)


def test_event_bundle_rejects_duplicate_transaction_ids():
    data = make_dataset(19)
    events = _event_bundle(data)
    events["transactions"] = list(events["transactions"])
    events["transactions"].append(dict(events["transactions"][0]))

    with pytest.raises(ValueError, match="Transaction IDs must be unique"):
        run_anomaly_baseline(events, [], seed=19)


def test_labels_reject_duplicate_transaction_ids():
    data = make_dataset(19)
    duplicate = dict(data["labels"][0])

    with pytest.raises(ValueError, match="Label IDs must be unique"):
        run_anomaly_baseline(_event_bundle(data), [duplicate, duplicate], seed=19)


def test_labels_reject_unknown_transaction_ids():
    data = make_dataset(19)
    labels = list(data["labels"]) + [{
        "txn_id": "not_in_event_stream",
        "scenario": "unknown",
    }]

    with pytest.raises(ValueError, match="known transactions"):
        run_anomaly_baseline(_event_bundle(data), labels, seed=19)


def test_labels_reject_unhashable_transaction_ids():
    data = make_dataset(19)
    labels = [{
        "txn_id": ["not", "hashable"],
        "scenario": "invalid",
    }]

    with pytest.raises(ValueError, match="hashable"):
        run_anomaly_baseline(_event_bundle(data), labels, seed=19)


def test_review_capacity_must_be_a_positive_integer():
    data = make_dataset(19)
    with pytest.raises(ValueError, match="positive integer"):
        run_anomaly_baseline(_event_bundle(data), [], seed=19, review_capacity=1.5)
