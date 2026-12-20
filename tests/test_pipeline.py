from pathlib import Path

import pytest

from fraudlab.db import connect, load_data
from fraudlab.evaluate import evaluate
from fraudlab.features import build_features
from fraudlab.generator import make_dataset
from fraudlab.policy import apply_policy
from fraudlab.report import CASES, write_case_studies
from fraudlab.rules import score_transaction


def _assert_sql_coverage(case_file, rows, data):
    scenario_labels = {
        scenario: [row for row in data["labels"] if row["scenario"] == scenario]
        for scenario in {
            "account_takeover",
            "mule_network",
            "reversal_abuse",
            "referral_farming",
            "new_payee_burst",
        }
    }
    transactions = {row["txn_id"]: row for row in data["transactions"]}

    if case_file == "account_takeover.sql":
        expected = {row["txn_id"] for row in scenario_labels["account_takeover"]}
        actual = {row["txn_id"] for row in rows}
        max_legitimate_rows = 0
    elif case_file == "mule_network.sql":
        expected = {row["txn_id"] for row in scenario_labels["mule_network"]}
        actual = {row["txn_id"] for row in rows}
        max_legitimate_rows = 0
    elif case_file == "reversal_abuse.sql":
        expected = {row["user_id"] for row in scenario_labels["reversal_abuse"]}
        actual = {row["user_id"] for row in rows}
        max_legitimate_rows = 1
    elif case_file == "referral_farming.sql":
        referred_users = {
            row["user_id"] for row in scenario_labels["referral_farming"]
        }
        expected = {
            row["referrer_user_id"] for row in data["referrals"]
            if row["referred_user_id"] in referred_users
        }
        actual = {row["referrer_user_id"] for row in rows}
        max_legitimate_rows = 0
    elif case_file == "new_payee_burst.sql":
        expected = {
            (transactions[row["txn_id"]]["user_id"],
             transactions[row["txn_id"]]["payee_key"])
            for row in scenario_labels["new_payee_burst"]
        }
        actual = {(row["user_id"], row["payee_key"]) for row in rows}
        max_legitimate_rows = 0
    else:
        raise AssertionError(f"No coverage contract for {case_file}")

    assert expected.issubset(actual), (
        f"{case_file} missed expected entities: {expected - actual}"
    )
    assert len(actual - expected) <= max_legitimate_rows, (
        f"{case_file} returned too many legitimate entities: {actual - expected}"
    )


@pytest.mark.parametrize("seed", [19, 23, 31])
def test_seeded_pipeline_and_sql_cases(tmp_path, seed):
    data = make_dataset(seed)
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
    assert metrics["flagged"]["false_positive_rate"] < 0.02

    connection = connect(str(tmp_path / "test.db"))
    try:
        load_data(connection, data)
        report_path = write_case_studies(connection, tmp_path / "case_studies.md", seed)
        report = Path(report_path).read_text(encoding="utf-8")
        assert all(case["title"] in report for case in CASES)
        if seed == 19:
            committed = Path("docs/case_studies.md").read_text(encoding="utf-8")
            assert report == committed
        for case in CASES:
            query = (Path("sql") / case["file"]).read_text(encoding="utf-8")
            rows = connection.execute(query).fetchall()
            assert "labels" not in query.lower()
            if case["file"] != "evolving_mule_network.sql":
                assert rows
                _assert_sql_coverage(case["file"], rows, data)
    finally:
        connection.close()


def test_cli_rejects_same_development_and_evaluation_seed(tmp_path):
    import pytest
    from fraudlab.cli import run

    with pytest.raises(ValueError, match="must be different"):
        run(19, 19, str(tmp_path / "fraud.db"), str(tmp_path / "cases.md"))


def test_mule_query_uses_only_prior_device_history(tmp_path):
    from fraudlab.db import connect, load_data

    data = {
        "users": [{"user_id": index, "signup_ts": 1} for index in range(1, 5)],
        "auth_events": [
            {"ts": 10, "user_id": 1, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 2000, "user_id": 2, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 2000, "user_id": 3, "device_id": "shared", "event_type": "login_ok"},
            {"ts": 2000, "user_id": 4, "device_id": "shared", "event_type": "login_ok"},
        ],
        "beneficiaries": [],
        "transactions": [
            {
                "txn_id": "in", "ts": 800, "user_id": 2, "product": "upi",
                "txn_type": "upi_transfer", "amount": 1000, "device_id": "other",
                "payee_key": "p1", "counterparty_user_id": 1,
                "ref_txn_id": None, "referral_id": None,
            },
            {
                "txn_id": "out", "ts": 1000, "user_id": 1, "product": "upi",
                "txn_type": "upi_transfer", "amount": 900, "device_id": "shared",
                "payee_key": "cash", "counterparty_user_id": None,
                "ref_txn_id": None, "referral_id": None,
            },
        ],
        "referrals": [],
        "labels": [],
    }
    connection = connect(str(tmp_path / "mule.db"))
    try:
        load_data(connection, data)
        query = (Path("sql") / "mule_network.sql").read_text(encoding="utf-8")
        rows = connection.execute(query).fetchall()
        assert rows == []
    finally:
        connection.close()


def test_evolving_mule_chain_is_detected(tmp_path):
    data = make_dataset(19, evolving_mules=True)
    features = build_features(data)
    detections = [apply_policy(score_transaction(row)) for row in features]
    metrics = evaluate(data["transactions"], detections, data["labels"])

    assert metrics["scenario_recall"]["evolving_mule_network"] == 1.0
    labelled = {
        row["txn_id"] for row in data["labels"]
        if row["scenario"] == "evolving_mule_network"
    }
    assert len(labelled) == 6
    detected = {
        row["txn_id"] for row in detections
        if "COORDINATED_NETWORK" in row["reasons"]
    }
    assert labelled.issubset(detected)

    connection = connect(str(tmp_path / "evolving.db"))
    try:
        load_data(connection, data)
        query = (Path("sql") / "evolving_mule_network.sql").read_text(encoding="utf-8")
        assert "labels" not in query.lower()
        rows = connection.execute(query).fetchall()
        assert rows
        labelled_ids = {
            row["txn_id"] for row in data["labels"]
            if row["scenario"] == "evolving_mule_network"
        }
        labelled_transfers = {
            row["txn_id"] for row in data["transactions"]
            if row["txn_id"] in labelled_ids
            and row["counterparty_user_id"] is not None
        }
        returned_ids = {
            row[column]
            for row in rows
            for column in ("first_txn", "second_txn", "third_txn")
        }
        assert labelled_transfers.issubset(returned_ids)
        unlabelled_paths = [
            row for row in rows
            if not labelled_ids.intersection({
                row["first_txn"], row["second_txn"], row["third_txn"],
            })
        ]
        assert len(unlabelled_paths) <= 3
        report_path = write_case_studies(
            connection, tmp_path / "case_studies-evolving.md", 19
        )
        report = Path(report_path).read_text(encoding="utf-8")
        committed = Path("docs/case_studies-evolving.md").read_text(encoding="utf-8")
        assert report == committed
    finally:
        connection.close()


def test_base_pipeline_has_no_evolving_mule_labels():
    data = make_dataset(19)
    assert "evolving_mule_network" not in {
        row["scenario"] for row in data["labels"]
    }
