from fraudlab.evaluate import evaluate
from fraudlab.features import build_features
from fraudlab.generator import make_dataset
from fraudlab.policy import apply_policy
from fraudlab.rules import RULE_VERSIONS, score_transaction


def _run(data, version, review_capacity):
    features = build_features(data)
    detections = [
        apply_policy(score_transaction(row, version=version))
        for row in features
    ]
    metrics = evaluate(
        data["transactions"],
        detections,
        data["labels"],
        review_capacity=review_capacity,
    )
    return {
        "metrics": metrics,
        "network_rule_fires": sum(
            "COORDINATED_NETWORK" in row["reasons"] for row in detections
        ),
    }


def compare_rule_versions(seed=19, user_count=500, review_capacity=50):
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if isinstance(user_count, bool) or not isinstance(user_count, int) or user_count < 238:
        raise ValueError("user_count must be an integer of at least 238")
    if (
        isinstance(review_capacity, bool)
        or not isinstance(review_capacity, int)
        or review_capacity < 1
    ):
        raise ValueError("review_capacity must be a positive integer")

    baseline = make_dataset(seed, user_count)
    evolving = make_dataset(seed, user_count, evolving_mules=True)
    versions = {}
    for version in RULE_VERSIONS:
        versions[version] = {
            "baseline": _run(baseline, version, review_capacity),
            "evolving_mules": _run(evolving, version, review_capacity),
        }

    return {
        "seed": seed,
        "users": user_count,
        "review_capacity": review_capacity,
        "change_in_v2": "COORDINATED_NETWORK",
        "versions": versions,
    }
