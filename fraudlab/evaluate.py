from collections import defaultdict


def _rates(actual, predicted):
    true_positive = sum(a and p for a, p in zip(actual, predicted))
    false_positive = sum((not a) and p for a, p in zip(actual, predicted))
    false_negative = sum(a and (not p) for a, p in zip(actual, predicted))
    true_negative = sum((not a) and (not p) for a, p in zip(actual, predicted))
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    fpr = false_positive / (false_positive + true_negative) if false_positive + true_negative else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_positive_rate": round(fpr, 4),
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "true_negative": true_negative,
    }


def evaluate(transactions, detections, labels, review_capacity=50):
    transaction_ids = [row["txn_id"] for row in transactions]
    detection_ids = [row["txn_id"] for row in detections]
    label_ids = [row["txn_id"] for row in labels]

    if len(transaction_ids) != len(set(transaction_ids)):
        raise ValueError("Transaction IDs must be unique")
    if len(detection_ids) != len(set(detection_ids)):
        raise ValueError("Detection IDs must be unique")
    if set(transaction_ids) != set(detection_ids):
        raise ValueError("Every transaction must have exactly one detection")
    if len(label_ids) != len(set(label_ids)):
        raise ValueError("Label IDs must be unique")
    if not set(label_ids).issubset(transaction_ids):
        raise ValueError("Labels must reference known transactions")
    if review_capacity < 1:
        raise ValueError("Review capacity must be positive")

    label_map = {row["txn_id"]: row["scenario"] for row in labels}
    detection_map = {row["txn_id"]: row for row in detections}
    ordered = sorted(
        (row for row in detections if row["decision"] in {"review", "hold", "block"}),
        key=lambda row: (-row["score"], row["txn_id"]),
    )
    actual = [row["txn_id"] in label_map for row in transactions]

    flagged = [
        detection_map[row["txn_id"]]["decision"] in {"review", "hold", "block"}
        for row in transactions
    ]
    actioned = [
        detection_map[row["txn_id"]]["decision"] in {"hold", "block"}
        for row in transactions
    ]
    top = ordered[:review_capacity]
    precision_top = (
        sum(row["txn_id"] in label_map for row in top) / len(top) if top else 0.0
    )

    scenario_recall = {}
    for scenario in sorted(set(label_map.values())):
        scenario_ids = {
            txn_id for txn_id, value in label_map.items() if value == scenario
        }
        detected = sum(
            detection_map[txn_id]["decision"] in {"review", "hold", "block"}
            for txn_id in scenario_ids
        )
        scenario_recall[scenario] = round(detected / len(scenario_ids), 4)

    held_fraud = 0.0
    held_legit = 0.0
    friction_users = set()
    control_stats = defaultdict(lambda: {
        "legitimate_transactions": 0,
        "legitimate_users": set(),
        "legitimate_value": 0.0,
        "fraud_transactions": 0,
        "review": 0,
        "hold": 0,
        "block": 0,
    })

    for tx in transactions:
        txn_id = tx["txn_id"]
        result = detection_map[txn_id]
        decision = result["decision"]
        is_fraud = txn_id in label_map

        if decision in {"review", "hold", "block"} and not is_fraud:
            friction_users.add(tx["user_id"])
        if decision in {"hold", "block"}:
            if is_fraud:
                held_fraud += tx["amount"]
            else:
                held_legit += tx["amount"]

        for control in result.get("controls", []):
            stats = control_stats[control]
            stats[decision] += 1
            if is_fraud:
                stats["fraud_transactions"] += 1
            else:
                stats["legitimate_transactions"] += 1
                stats["legitimate_users"].add(tx["user_id"])
                stats["legitimate_value"] += tx["amount"]

    friction_by_control = {
        control: {
            "legitimate_transactions": stats["legitimate_transactions"],
            "legitimate_users": len(stats["legitimate_users"]),
            "legitimate_value": round(stats["legitimate_value"], 2),
            "fraud_transactions": stats["fraud_transactions"],
            "decisions": {
                "review": stats["review"],
                "hold": stats["hold"],
                "block": stats["block"],
            },
        }
        for control, stats in sorted(control_stats.items())
    }

    return {
        "transactions": len(transactions),
        "fraud_transactions": len(label_map),
        "flagged": _rates(actual, flagged),
        "actioned": _rates(actual, actioned),
        "precision_at_capacity": round(precision_top, 4),
        "review_capacity": review_capacity,
        "scenario_recall": scenario_recall,
        "prevention_impact": {
            "fraud_value_held_or_blocked": round(held_fraud, 2),
            "legitimate_value_held_or_blocked": round(held_legit, 2),
            "legitimate_users_with_friction": len(friction_users),
        },
        "customer_friction_by_control": friction_by_control,
    }
