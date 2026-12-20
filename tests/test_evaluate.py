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


def test_customer_friction_is_reported_by_control():
    transactions = [
        {"txn_id": "fraud", "user_id": 1, "amount": 500},
        {"txn_id": "normal_one", "user_id": 2, "amount": 100},
        {"txn_id": "normal_two", "user_id": 2, "amount": 200},
        {"txn_id": "clear", "user_id": 3, "amount": 300},
    ]
    detections = [
        {
            "txn_id": "fraud", "score": 90, "decision": "block",
            "reasons": ["REFERRAL_CLUSTER"], "controls": ["Step-up"],
        },
        {
            "txn_id": "normal_one", "score": 50, "decision": "review",
            "reasons": ["NEW_PAYEE"], "controls": ["Step-up", "Rate limit"],
        },
        {
            "txn_id": "normal_two", "score": 60, "decision": "hold",
            "reasons": ["PAYEE_VELOCITY"], "controls": ["Step-up"],
        },
        {
            "txn_id": "clear", "score": 0, "decision": "allow",
            "reasons": [], "controls": [],
        },
    ]
    labels = [{"txn_id": "fraud", "user_id": 1, "scenario": "referral_farming"}]

    result = evaluate(transactions, detections, labels)
    friction = result["customer_friction_by_control"]

    assert friction["Step-up"] == {
        "legitimate_transactions": 2,
        "legitimate_users": 1,
        "legitimate_value": 300,
        "fraud_transactions": 1,
        "decisions": {"review": 1, "hold": 1, "block": 0},
    }
    assert friction["Rate limit"]["legitimate_transactions"] == 1
    assert friction["Rate limit"]["legitimate_users"] == 1
