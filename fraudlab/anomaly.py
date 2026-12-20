from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from fraudlab.features import build_features
from fraudlab.policy import apply_policy
from fraudlab.rules import score_transaction

SPEND_TYPES = {"pay", "upi_transfer", "bill_pay"}

FEATURE_KEYS = (
    "amount",
    "amount_ratio",
    "new_device_recent",
    "failed_logins_24h",
    "cred_change_6h",
    "new_payee_24h",
    "velocity_1h",
    "shared_device_users",
    "inbound_30m",
    "pass_through_ratio",
    "reversal_ratio",
    "referrals_24h",
    "referral_cluster_24h",
    "referred_shares_device_with_referrer",
    "rewarded_payment_reversed",
    "network_component_size",
    "network_transfer_links_30m",
)


def _matrix(rows):
    values = []
    for row in rows:
        values.append([
            float(row.get(key, 0) or 0) for key in FEATURE_KEYS
        ] + [
            float(row["txn_type"] in SPEND_TYPES),
            float(row["txn_type"] == "reversal"),
            float(row["txn_type"] == "reward_credit"),
        ])
    return values


def _split_by_time(rows, train_share):
    if not 0 < train_share < 1:
        raise ValueError("train_share must be between 0 and 1")

    ordered = sorted(rows, key=lambda row: (row["ts"], row["txn_id"]))
    if len(ordered) < 2:
        raise ValueError("At least two transactions are required")

    split_at = max(1, min(len(ordered) - 1, int(len(ordered) * train_share)))
    cutoff = ordered[split_at]["ts"]
    train = [row for row in ordered if row["ts"] < cutoff]
    test = [row for row in ordered if row["ts"] >= cutoff]

    if not train or not test:
        raise ValueError("Time split must contain training and test transactions")
    return train, test, cutoff


def _capacity_metrics(ranked, labels, test_count, capacity):
    top = ranked[:capacity]
    found = {txn_id for txn_id, _ in top}
    true_positive = len(found.intersection(labels))
    false_positive = len(top) - true_positive
    legitimate_count = test_count - len(labels)

    scenario_recall = {}
    for scenario in sorted(set(labels.values())):
        scenario_ids = {
            txn_id for txn_id, value in labels.items() if value == scenario
        }
        scenario_recall[scenario] = round(
            len(found.intersection(scenario_ids)) / len(scenario_ids), 4
        )

    return {
        "alerts": len(top),
        "precision_at_capacity": round(
            true_positive / len(top), 4
        ) if top else 0.0,
        "recall_at_capacity": round(
            true_positive / len(labels), 4
        ) if labels else 0.0,
        "false_positive_rate_at_capacity": round(
            false_positive / legitimate_count, 4
        ) if legitimate_count else 0.0,
        "scenario_recall_at_capacity": scenario_recall,
    }


def run_anomaly_baseline(events, labels, seed=19, train_share=0.4, review_capacity=50):
    if review_capacity < 1:
        raise ValueError("review_capacity must be positive")

    features = build_features(events)
    train_rows, test_rows, cutoff = _split_by_time(features, train_share)

    scaler = StandardScaler()
    train_matrix = scaler.fit_transform(_matrix(train_rows))
    test_matrix = scaler.transform(_matrix(test_rows))

    model = IsolationForest(
        n_estimators=150,
        contamination=0.02,
        random_state=seed,
        n_jobs=1,
    )
    model.fit(train_matrix)

    scores = -model.decision_function(test_matrix)
    anomaly_ranked = sorted(
        zip(
            (row["txn_id"] for row in test_rows),
            scores,
        ),
        key=lambda item: (-float(item[1]), item[0]),
    )

    rule_ranked = []
    for row in test_rows:
        result = apply_policy(score_transaction(row))
        if result["decision"] in {"review", "hold", "block"}:
            rule_ranked.append((row["txn_id"], result["score"]))
    rule_ranked.sort(key=lambda item: (-item[1], item[0]))

    test_ids = {row["txn_id"] for row in test_rows}
    test_labels = {
        row["txn_id"]: row["scenario"]
        for row in labels
        if row["txn_id"] in test_ids
    }

    return {
        "seed": seed,
        "train_share": train_share,
        "cutoff_ts": cutoff,
        "training": {
            "transactions": len(train_rows),
            "start_ts": min(row["ts"] for row in train_rows),
            "end_ts": max(row["ts"] for row in train_rows),
        },
        "test": {
            "transactions": len(test_rows),
            "fraud_transactions": len(test_labels),
            "start_ts": min(row["ts"] for row in test_rows),
            "end_ts": max(row["ts"] for row in test_rows),
        },
        "review_capacity": review_capacity,
        "labels_used_for_training": False,
        "anomaly_model": _capacity_metrics(
            anomaly_ranked, test_labels, len(test_rows), review_capacity
        ),
        "rules": _capacity_metrics(
            rule_ranked, test_labels, len(test_rows), review_capacity
        ),
    }
