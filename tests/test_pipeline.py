from pathlib import Path

from fraudlab.db import connect, load_data
from fraudlab.evaluate import evaluate
from fraudlab.features import build_features
from fraudlab.generator import make_dataset
from fraudlab.policy import apply_policy
from fraudlab.report import CASES, write_case_studies
from fraudlab.rules import score_transaction


def test_seeded_pipeline_and_sql_cases(tmp_path):
    data = make_dataset(19)
    features = build_features(data)
    detections = [apply_policy(score_transaction(row)) for row in features]
    metrics = evaluate(data["transactions"], detections, data["labels"])

    assert metrics["transactions"] == len(data["transactions"])
    assert set(metrics["scenario_recall"]) == {
        "account_takeover",
        "mule_network",
        "reversal_abuse",
        "referral_farming",
        "new_payee_burst",
    }
    assert metrics["flagged"]["false_positive_rate"] < 0.02
    assert metrics["scenario_recall"]["account_takeover"] == 1.0
    assert metrics["scenario_recall"]["mule_network"] == 1.0
    assert metrics["scenario_recall"]["referral_farming"] == 1.0
    assert metrics["scenario_recall"]["new_payee_burst"] == 0.5
    assert metrics["scenario_recall"]["reversal_abuse"] >= 0.65

    connection = connect(str(tmp_path / "test.db"))
    try:
        load_data(connection, data)
        report_path = write_case_studies(connection, tmp_path / "case_studies.md")
        report = Path(report_path).read_text(encoding="utf-8")
        assert all(case["title"] in report for case in CASES)
        for case in CASES:
            query = (Path("sql") / case["file"]).read_text(encoding="utf-8")
            assert connection.execute(query).fetchall()
    finally:
        connection.close()
