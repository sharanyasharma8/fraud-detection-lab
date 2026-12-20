from fraudlab.evaluate import evaluate


def test_precision_at_capacity_uses_only_queued_alerts():
    transactions = [
        {"txn_id": "fraud", "user_id": 1, "amount": 500},
        {"txn_id": "normal", "user_id": 2, "amount": 100},
    ]
    detections = [
        {
            "txn_id": "fraud", "score": 50, "decision": "review",
            "reasons": ["NEW_PAYEE"], "controls": [],
        },
        {
            "txn_id": "normal", "score": 0, "decision": "allow",
            "reasons": [], "controls": [],
        },
    ]
    labels = [{"txn_id": "fraud", "user_id": 1, "scenario": "new_payee_burst"}]
    metrics = evaluate(transactions, detections, labels, review_capacity=50)
    assert metrics["precision_at_capacity"] == 1.0



def test_evaluator_rejects_missing_detections():
    import pytest

    with pytest.raises(ValueError, match="exactly one detection"):
        evaluate(
            [{"txn_id": "one", "user_id": 1, "amount": 100}],
            [],
            [],
        )


def test_evaluator_rejects_unknown_labels():
    import pytest

    with pytest.raises(ValueError, match="known transactions"):
        evaluate(
            [{"txn_id": "one", "user_id": 1, "amount": 100}],
            [{
                "txn_id": "one", "score": 0, "decision": "allow",
                "reasons": [], "controls": [],
            }],
            [{"txn_id": "other", "user_id": 1, "scenario": "test"}],
        )
