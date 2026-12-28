"""Multi-seed evaluation for temporal graph models."""

from statistics import mean, pstdev

from fraudlab.generator import make_dataset
from fraudlab.graph_learning import run_gnn_experiment


METRIC_PATHS = (
    ("precision_at_capacity",),
    ("recall_at_capacity",),
    ("false_positive_rate_at_capacity",),
    ("ranking", "average_precision"),
    ("ranking", "roc_auc"),
)


def _nested_value(mapping, path):
    value = mapping
    for key in path:
        value = value[key]
    return value


def _summarize(values):
    numeric = [float(value) for value in values if value is not None]
    if not numeric:
        return {"mean": None, "std": None, "runs": 0}
    return {
        "mean": round(mean(numeric), 4),
        "std": round(pstdev(numeric), 4),
        "runs": len(numeric),
    }


def run_gnn_sweep(
    seeds=(19, 23, 31),
    user_count=500,
    graph_share=0.4,
    train_share=0.5,
    review_capacity=50,
    epochs=30,
    hidden_channels=24,
    include_ablations=False,
    evolving_mules=False,
):
    """Evaluate the same graph protocol independently across synthetic seeds."""
    seeds = tuple(seeds)
    if len(seeds) < 2:
        raise ValueError("At least two distinct seeds are required for a sweep")
    if any(isinstance(seed, bool) or not isinstance(seed, int) for seed in seeds):
        raise ValueError("Every sweep seed must be an integer")
    if len(set(seeds)) != len(seeds):
        raise ValueError("Sweep seeds must be distinct")
    if isinstance(user_count, bool) or not isinstance(user_count, int) or user_count < 238:
        raise ValueError("user_count must be an integer of at least 238")
    if not isinstance(include_ablations, bool):
        raise ValueError("include_ablations must be a boolean")

    per_seed = []
    for seed in seeds:
        data = make_dataset(seed, user_count, evolving_mules)
        events = {
            key: data[key]
            for key in ("auth_events", "beneficiaries", "transactions", "referrals")
        }
        result = run_gnn_experiment(
            events,
            data["labels"],
            seed=seed,
            graph_share=graph_share,
            train_share=train_share,
            review_capacity=review_capacity,
            epochs=epochs,
            hidden_channels=hidden_channels,
            include_ablations=include_ablations,
        )
        per_seed.append(result)

    model_names = set(per_seed[0]["models"])
    if any(set(result["models"]) != model_names for result in per_seed[1:]):
        raise ValueError("Every seed must produce the same model set")

    summary = {}
    for model_name in sorted(model_names):
        summary[model_name] = {
            ".".join(path): _summarize([
                _nested_value(result["models"][model_name], path)
                for result in per_seed
            ])
            for path in METRIC_PATHS
        }
        scenario_names = set()
        for result in per_seed:
            scenario_names.update(
                result["models"][model_name]["scenario_recall_at_capacity"]
            )
        summary[model_name]["scenario_recall_at_capacity"] = {
            scenario: _summarize([
                result["models"][model_name]["scenario_recall_at_capacity"].get(scenario)
                for result in per_seed
            ])
            for scenario in sorted(scenario_names)
        }

    return {
        "experiment": "temporal_gnn_multi_seed_sweep",
        "seeds": list(seeds),
        "user_count": user_count,
        "review_capacity": review_capacity,
        "graph_share": graph_share,
        "train_share": train_share,
        "epochs": epochs,
        "hidden_channels": hidden_channels,
        "edge_ablations_enabled": include_ablations,
        "evolving_mules": evolving_mules,
        "per_seed": per_seed,
        "summary": summary,
        "limitations": [
            "All runs use the same synthetic generator design and are not independent real-world validation.",
            "Mean and standard deviation summarize variation across generator seeds, not uncertainty on production performance.",
            "The graph snapshot and supervised/test time windows are rebuilt independently within each seed.",
        ],
    }
