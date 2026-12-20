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
