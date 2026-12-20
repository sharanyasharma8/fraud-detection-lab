import argparse
import json

from fraudlab.db import connect, load_data
from fraudlab.evaluate import evaluate
from fraudlab.features import build_features
from fraudlab.generator import make_dataset
from fraudlab.policy import apply_policy
from fraudlab.report import write_case_studies
from fraudlab.rules import score_transaction


def run(seed, eval_seed, db_path, report_path):
    development = make_dataset(seed)
    for row in build_features(development):
        score_transaction(row)

    data = make_dataset(eval_seed)
    features = build_features(data)
    detections = [apply_policy(score_transaction(row)) for row in features]
    metrics = evaluate(data["transactions"], detections, data["labels"])

    connection = connect(db_path)
    try:
        load_data(connection, data)
        write_case_studies(connection, report_path)
    finally:
        connection.close()

    print(json.dumps({
        "development_seed": seed,
        "evaluation_seed": eval_seed,
        "metrics": metrics,
        "database": db_path,
        "case_studies": report_path,
    }, indent=2))
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Run the fraud detection lab")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="Generate data, detect and evaluate")
    run_parser.add_argument("--seed", type=int, default=7)
    run_parser.add_argument("--eval-seed", type=int, default=19)
    run_parser.add_argument("--db", default="data/fraud.db")
    run_parser.add_argument("--report", default="docs/case_studies.md")
    args = parser.parse_args()

    if args.command == "run":
        run(args.seed, args.eval_seed, args.db, args.report)


if __name__ == "__main__":
    main()
