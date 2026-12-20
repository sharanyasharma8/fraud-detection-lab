from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from fraudlab.anomaly import (
    _capacity_metrics,
    _event_transaction_ids,
    _label_map,
    _matrix,
)
from fraudlab.features import build_features
from fraudlab.policy import apply_policy
from fraudlab.rules import score_transaction


def _features(events):
    transaction_ids = _event_transaction_ids(events)
    rows = build_features(events)
    feature_ids = [row["txn_id"] for row in rows]
    if len(feature_ids) != len(transaction_ids) or set(feature_ids) != transaction_ids:
        raise ValueError("Feature rows must map one-to-one to input transactions")
    return rows, transaction_ids


def _rank(rows, scores):
    return sorted(
        ((row["txn_id"], float(score)) for row, score in zip(rows, scores)),
        key=lambda item: (-item[1], item[0]),
    )


def compare_models(
    train_events,
    train_labels,
    test_events,
    test_labels,
    train_seed=7,
    test_seed=19,
    review_capacity=50,
):
    if (
        isinstance(train_seed, bool)
        or not isinstance(train_seed, int)
        or isinstance(test_seed, bool)
        or not isinstance(test_seed, int)
    ):
        raise ValueError("Seeds must be integers")
    if train_seed == test_seed:
        raise ValueError("Training and evaluation seeds must be different")
    if (
        isinstance(review_capacity, bool)
        or not isinstance(review_capacity, int)
        or review_capacity < 1
    ):
        raise ValueError("review_capacity must be a positive integer")

    train_rows, train_ids = _features(train_events)
    test_rows, test_ids = _features(test_events)
    train_label_map = _label_map(train_labels, train_ids)
    train_y = [int(row["txn_id"] in train_label_map) for row in train_rows]

    positive_count = sum(train_y)
    negative_count = len(train_y) - positive_count
    if not positive_count or not negative_count:
        raise ValueError("Training data must contain fraud and legitimate transactions")

    train_matrix = _matrix(train_rows)
    test_matrix = _matrix(test_rows)

    scaler = StandardScaler()
    train_scaled = scaler.fit_transform(train_matrix)
    test_scaled = scaler.transform(test_matrix)

    logistic = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=train_seed,
    )
    logistic.fit(train_scaled, train_y)
    logistic_scores = logistic.predict_proba(test_scaled)[:, 1]

    gradient = GradientBoostingClassifier(
        n_estimators=100,
        learning_rate=0.05,
        max_depth=2,
        min_samples_leaf=10,
        random_state=train_seed,
    )
    sample_weights = [
        len(train_y) / (2 * positive_count) if label
        else len(train_y) / (2 * negative_count)
        for label in train_y
    ]
    gradient.fit(train_matrix, train_y, sample_weight=sample_weights)
    gradient_scores = gradient.predict_proba(test_matrix)[:, 1]

    rule_ranked = []
    for row in test_rows:
        result = apply_policy(score_transaction(row, version="v2"))
        if result["decision"] in {"review", "hold", "block"}:
            rule_ranked.append((row["txn_id"], result["score"]))
    rule_ranked.sort(key=lambda item: (-item[1], item[0]))

    test_label_map = _label_map(test_labels, test_ids)

    return {
        "training": {
            "seed": train_seed,
            "transactions": len(train_rows),
            "fraud_transactions": positive_count,
            "legitimate_transactions": negative_count,
        },
        "test": {
            "seed": test_seed,
            "transactions": len(test_rows),
            "fraud_transactions": len(test_label_map),
        },
        "review_capacity": review_capacity,
        "labels_used_for_training": True,
        "models": {
            "logistic_regression": _capacity_metrics(
                _rank(test_rows, logistic_scores),
                test_label_map,
                len(test_rows),
                review_capacity,
            ),
            "gradient_boosting": _capacity_metrics(
                _rank(test_rows, gradient_scores),
                test_label_map,
                len(test_rows),
                review_capacity,
            ),
            "rules_v2": _capacity_metrics(
                rule_ranked,
                test_label_map,
                len(test_rows),
                review_capacity,
            ),
        },
    }
