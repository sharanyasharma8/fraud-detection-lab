import math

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
        txn_type = row.get("txn_type")
        if not isinstance(txn_type, str) or not txn_type:
            raise ValueError("Every feature row must include a transaction type")

        numeric_features = []
        for key in FEATURE_KEYS:
            raw_value = row.get(key, 0)
            try:
                value = float(0 if raw_value is None else raw_value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Feature {key} must be numeric") from exc
            if not math.isfinite(value):
                raise ValueError(f"Feature {key} must be finite")
            numeric_features.append(value)

        values.append(numeric_features + [
            float(txn_type in SPEND_TYPES),
            float(txn_type == "reversal"),
            float(txn_type == "reward_credit"),
        ])
    return values


def _split_by_time(rows, train_share):
    if (
        isinstance(train_share, bool)
        or not isinstance(train_share, (int, float))
        or not math.isfinite(train_share)
        or not 0 < train_share < 1
    ):
        raise ValueError("train_share must be a finite number between 0 and 1")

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


def _event_transaction_ids(events):
    if not isinstance(events, dict):
        raise ValueError("events must be a dictionary of event tables")
    if "labels" in events:
        raise ValueError("Keep evaluation labels separate from model event tables")

    required_tables = {"auth_events", "beneficiaries", "transactions", "referrals"}
    missing_tables = required_tables.difference(events)
    if missing_tables:
        missing = ", ".join(sorted(missing_tables))
        raise ValueError(f"Missing event tables: {missing}")

    transactions = events["transactions"]
    try:
        transaction_ids = [row["txn_id"] for row in transactions]
    except (KeyError, TypeError) as exc:
        raise ValueError("Every transaction must include a transaction ID") from exc

    if any(txn_id is None or txn_id == "" for txn_id in transaction_ids):
        raise ValueError("Transaction IDs must be non-empty")
    try:
        unique_count = len(set(transaction_ids))
    except TypeError as exc:
        raise ValueError("Transaction IDs must be hashable") from exc
    if unique_count != len(transaction_ids):
        raise ValueError("Transaction IDs must be unique")
    return set(transaction_ids)


def _label_map(labels, transaction_ids):
    try:
        label_rows = list(labels)
    except TypeError as exc:
        raise ValueError("labels must be an iterable of evaluation records") from exc

    label_ids = []
    label_map = {}
    for row in label_rows:
        if not isinstance(row, dict):
            raise ValueError("Every label must be a dictionary")
        txn_id = row.get("txn_id")
        scenario = row.get("scenario")
        if txn_id is None or txn_id == "":
            raise ValueError("Every label must include a transaction ID")
        if not isinstance(scenario, str) or not scenario.strip():
            raise ValueError("Every label must include a non-empty scenario")
        try:
            hash(txn_id)
        except TypeError as exc:
            raise ValueError("Label transaction IDs must be hashable") from exc
        label_ids.append(txn_id)
        label_map[txn_id] = scenario

    try:
        unique_label_count = len(set(label_ids))
    except TypeError as exc:
        raise ValueError("Label transaction IDs must be hashable") from exc
    if unique_label_count != len(label_ids):
        raise ValueError("Label IDs must be unique")
    if not set(label_ids).issubset(transaction_ids):
        raise ValueError("Labels must reference known transactions")
    return label_map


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


def run_anomaly_baseline(
    events, labels, seed=19, train_share=0.4, review_capacity=50
):
    if (
        isinstance(review_capacity, bool)
        or not isinstance(review_capacity, int)
        or review_capacity < 1
    ):
        raise ValueError("review_capacity must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    transaction_ids = _event_transaction_ids(events)
    features = build_features(events)
    feature_ids = [row["txn_id"] for row in features]
    if len(feature_ids) != len(transaction_ids) or set(feature_ids) != transaction_ids:
        raise ValueError("Feature rows must map one-to-one to input transactions")

    train_rows, test_rows, cutoff = _split_by_time(features, train_share)

    # Labels are first read after model fitting and test-period scoring.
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
    all_labels = _label_map(labels, transaction_ids)
    test_labels = {
        txn_id: scenario
        for txn_id, scenario in all_labels.items()
        if txn_id in test_ids
    }

    actual_train_share = len(train_rows) / len(features)
    return {
        "seed": seed,
        "train_share": train_share,
        "actual_train_share": round(actual_train_share, 4),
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
