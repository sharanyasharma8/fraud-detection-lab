import argparse
import json

from fraudlab.db import connect, load_data
from fraudlab.evaluate import evaluate
from fraudlab.features import build_features
from fraudlab.generator import make_dataset
from fraudlab.policy import apply_policy
from fraudlab.report import write_case_studies
from fraudlab.rules import score_transaction


def run(seed, eval_seed, db_path, report_path, user_count=500, evolving_mules=False):
    if seed == eval_seed:
        raise ValueError("Development and evaluation seeds must be different")
    development = make_dataset(seed, user_count, evolving_mules)
    development_features = build_features(development)
    development_detections = [
        apply_policy(score_transaction(row)) for row in development_features
    ]
    development_metrics = evaluate(
        development["transactions"], development_detections, development["labels"]
    )

    data = make_dataset(eval_seed, user_count, evolving_mules)
    features = build_features(data)
    detections = [apply_policy(score_transaction(row)) for row in features]
    metrics = evaluate(data["transactions"], detections, data["labels"])

    connection = connect(db_path)
    try:
        load_data(connection, data)
        write_case_studies(connection, report_path, eval_seed)
    finally:
        connection.close()

    print(json.dumps({
        "development_seed": seed,
        "development_metrics": development_metrics,
        "evaluation_seed": eval_seed,
        "held_out_metrics": metrics,
        "database": db_path,
        "case_studies": report_path,
    }, indent=2))
    return metrics


def run_anomaly(seed, user_count, train_share, capacity, evolving_mules):
    from fraudlab.anomaly import run_anomaly_baseline

    data = make_dataset(seed, user_count, evolving_mules)
    events = {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }
    result = run_anomaly_baseline(
        events,
        data["labels"],
        seed=seed,
        train_share=train_share,
        review_capacity=capacity,
    )
    print(json.dumps(result, indent=2))
    return result


def run_models(train_seed, test_seed, user_count, capacity, evolving_mules):
    from fraudlab.model_comparison import compare_models

    train = make_dataset(train_seed, user_count, evolving_mules)
    test = make_dataset(test_seed, user_count, evolving_mules)
    events = ("auth_events", "beneficiaries", "transactions", "referrals")
    result = compare_models(
        {key: train[key] for key in events},
        train["labels"],
        {key: test[key] for key in events},
        test["labels"],
        train_seed=train_seed,
        test_seed=test_seed,
        review_capacity=capacity,
    )
    print(json.dumps(result, indent=2))
    return result


def run_gnn(seed, user_count, graph_share, train_share, capacity, epochs,
            hidden_channels, evolving_mules, include_ablations):
    from fraudlab.graph_learning import run_gnn_experiment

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
        review_capacity=capacity,
        epochs=epochs,
        hidden_channels=hidden_channels,
        include_ablations=include_ablations,
    )
    print(json.dumps(result, indent=2))
    return result


def run_gnn_sweep_cli(seeds, user_count, graph_share, train_share, capacity,
                       epochs, hidden_channels, include_ablations, evolving_mules):
    from fraudlab.graph_sweep import run_gnn_sweep

    result = run_gnn_sweep(
        seeds=seeds,
        user_count=user_count,
        graph_share=graph_share,
        train_share=train_share,
        review_capacity=capacity,
        epochs=epochs,
        hidden_channels=hidden_channels,
        include_ablations=include_ablations,
        evolving_mules=evolving_mules,
    )
    print(json.dumps(result, indent=2))
    return result


def run_rl(seed, user_count, graph_share, train_share, budget_fraction,
           gnn_epochs, hidden_channels, q_episodes, dqn_episodes):
    from fraudlab.rl_optimization import run_rl_experiment

    data = make_dataset(seed, user_count)
    events = {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }
    result = run_rl_experiment(
        events,
        data["labels"],
        seed=seed,
        graph_share=graph_share,
        train_share=train_share,
        budget_fraction=budget_fraction,
        gnn_epochs=gnn_epochs,
        hidden_channels=hidden_channels,
        q_episodes=q_episodes,
        dqn_episodes=dqn_episodes,
    )
    print(json.dumps(result, indent=2))
    return result


def run_elliptic(features_path, classes_path, edges_path, train_end_step,
                 capacity, epochs, hidden_channels, seed):
    from fraudlab.elliptic_benchmark import (
        load_elliptic_dataset,
        run_elliptic_benchmark,
    )

    data = load_elliptic_dataset(features_path, classes_path, edges_path)
    result = run_elliptic_benchmark(
        data,
        train_end_step=train_end_step,
        review_capacity=capacity,
        epochs=epochs,
        hidden_channels=hidden_channels,
        seed=seed,
    )
    print(json.dumps(result, indent=2))
    return result


def run_rules(seed, user_count, capacity):
    from fraudlab.rule_comparison import compare_rule_versions

    result = compare_rule_versions(seed, user_count, capacity)
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description="Run the fraud detection lab")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="Generate data, detect and evaluate")
    run_parser.add_argument("--seed", type=int, default=7)
    run_parser.add_argument("--eval-seed", type=int, default=19)
    run_parser.add_argument("--users", type=int, default=500)
    run_parser.add_argument("--evolving-mules", action="store_true")
    run_parser.add_argument("--db", default="data/fraud.db")
    run_parser.add_argument("--report", default="docs/case_studies.md")

    anomaly_parser = commands.add_parser(
        "anomaly", help="Compare an unsupervised anomaly baseline with the rules"
    )
    anomaly_parser.add_argument("--seed", type=int, default=19)
    anomaly_parser.add_argument("--users", type=int, default=500)
    anomaly_parser.add_argument("--train-share", type=float, default=0.4)
    anomaly_parser.add_argument("--capacity", type=int, default=50)
    anomaly_parser.add_argument("--evolving-mules", action="store_true")

    model_parser = commands.add_parser(
        "models", help="Compare supervised models on a held-out seed"
    )
    model_parser.add_argument("--train-seed", type=int, default=7)
    model_parser.add_argument("--test-seed", type=int, default=19)
    model_parser.add_argument("--users", type=int, default=500)
    model_parser.add_argument("--capacity", type=int, default=50)
    model_parser.add_argument("--evolving-mules", action="store_true")

    gnn_parser = commands.add_parser(
        "gnn", help="Compare GCN, GraphSAGE and R-GCN models with the rule queue"
    )
    gnn_parser.add_argument("--seed", type=int, default=19)
    gnn_parser.add_argument("--users", type=int, default=500)
    gnn_parser.add_argument("--graph-share", type=float, default=0.4)
    gnn_parser.add_argument("--train-share", type=float, default=0.5)
    gnn_parser.add_argument("--capacity", type=int, default=50)
    gnn_parser.add_argument("--epochs", type=int, default=30)
    gnn_parser.add_argument("--hidden-channels", type=int, default=24)
    gnn_parser.add_argument("--evolving-mules", action="store_true")
    gnn_parser.add_argument("--ablations", action="store_true",
                            help="Run R-GCN edge-type ablations")

    gnn_sweep_parser = commands.add_parser(
        "gnn-sweep", help="Run temporal graph models across multiple synthetic seeds"
    )
    gnn_sweep_parser.add_argument("--seeds", type=int, nargs="+", default=[19, 23, 31])
    gnn_sweep_parser.add_argument("--users", type=int, default=500)
    gnn_sweep_parser.add_argument("--graph-share", type=float, default=0.4)
    gnn_sweep_parser.add_argument("--train-share", type=float, default=0.5)
    gnn_sweep_parser.add_argument("--capacity", type=int, default=50)
    gnn_sweep_parser.add_argument("--epochs", type=int, default=30)
    gnn_sweep_parser.add_argument("--hidden-channels", type=int, default=24)
    gnn_sweep_parser.add_argument("--ablations", action="store_true")
    gnn_sweep_parser.add_argument("--evolving-mules", action="store_true")

    rl_parser = commands.add_parser(
        "rl", help="Train Q-learning and DQN review-budget policies"
    )
    rl_parser.add_argument("--seed", type=int, default=19)
    rl_parser.add_argument("--users", type=int, default=500)
    rl_parser.add_argument("--graph-share", type=float, default=0.4)
    rl_parser.add_argument("--train-share", type=float, default=0.5)
    rl_parser.add_argument("--budget-fraction", type=float, default=0.05)
    rl_parser.add_argument("--gnn-epochs", type=int, default=30)
    rl_parser.add_argument("--hidden-channels", type=int, default=24)
    rl_parser.add_argument("--q-episodes", type=int, default=30)
    rl_parser.add_argument("--dqn-episodes", type=int, default=8)

    elliptic_parser = commands.add_parser(
        "elliptic", help="Run the external Elliptic++ temporal graph benchmark"
    )
    elliptic_parser.add_argument(
        "--features", default="data/ellipticplusplus/txs_features.csv"
    )
    elliptic_parser.add_argument(
        "--classes", default="data/ellipticplusplus/txs_classes.csv"
    )
    elliptic_parser.add_argument(
        "--edges", default="data/ellipticplusplus/txs_edgelist.csv"
    )
    elliptic_parser.add_argument("--train-end-step", type=int, default=34)
    elliptic_parser.add_argument("--capacity", type=int, default=200)
    elliptic_parser.add_argument("--epochs", type=int, default=30)
    elliptic_parser.add_argument("--hidden-channels", type=int, default=32)
    elliptic_parser.add_argument("--seed", type=int, default=19)

    rule_parser = commands.add_parser(
        "rules", help="Compare rule versions on evolving mule activity"
    )
    rule_parser.add_argument("--seed", type=int, default=19)
    rule_parser.add_argument("--users", type=int, default=500)
    rule_parser.add_argument("--capacity", type=int, default=50)

    args = parser.parse_args()

    if args.command == "anomaly":
        run_anomaly(
            args.seed, args.users, args.train_share,
            args.capacity, args.evolving_mules,
        )
    elif args.command == "models":
        run_models(
            args.train_seed, args.test_seed, args.users,
            args.capacity, args.evolving_mules,
        )
    elif args.command == "gnn":
        run_gnn(
            args.seed, args.users, args.graph_share, args.train_share,
            args.capacity, args.epochs, args.hidden_channels, args.evolving_mules,
            args.ablations,
        )
    elif args.command == "gnn-sweep":
        run_gnn_sweep_cli(
            args.seeds, args.users, args.graph_share, args.train_share,
            args.capacity, args.epochs, args.hidden_channels,
            args.ablations, args.evolving_mules,
        )
    elif args.command == "rl":
        run_rl(
            args.seed, args.users, args.graph_share, args.train_share,
            args.budget_fraction, args.gnn_epochs, args.hidden_channels,
            args.q_episodes, args.dqn_episodes,
        )
    elif args.command == "elliptic":
        run_elliptic(
            args.features, args.classes, args.edges, args.train_end_step,
            args.capacity, args.epochs, args.hidden_channels, args.seed,
        )
    elif args.command == "rules":
        run_rules(args.seed, args.users, args.capacity)
    elif args.command == "run":
        run(
            args.seed, args.eval_seed, args.db, args.report,
            args.users, args.evolving_mules,
        )


if __name__ == "__main__":
    main()
