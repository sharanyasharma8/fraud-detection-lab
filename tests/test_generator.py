from fraudlab.generator import make_dataset


def test_generator_is_deterministic():
    assert make_dataset(13, user_count=238) == make_dataset(13, user_count=238)


def test_generator_changes_with_seed():
    assert make_dataset(13, user_count=238) != make_dataset(14, user_count=238)


def test_all_fraud_scenarios_are_present():
    data = make_dataset(19)
    scenarios = {row["scenario"] for row in data["labels"]}
    assert scenarios == {
        "account_takeover",
        "mule_network",
        "reversal_abuse",
        "referral_farming",
        "new_payee_burst",
    }


def test_labels_are_unique_by_transaction():
    data = make_dataset(19)
    txn_ids = [row["txn_id"] for row in data["labels"]]
    assert len(txn_ids) == len(set(txn_ids))


def test_all_event_users_exist():
    data = make_dataset(19, user_count=238)
    user_ids = {row["user_id"] for row in data["users"]}

    assert all(row["user_id"] in user_ids for row in data["auth_events"])
    assert all(row["user_id"] in user_ids for row in data["beneficiaries"])
    assert all(row["user_id"] in user_ids for row in data["transactions"])
    assert all(
        row["counterparty_user_id"] in user_ids
        for row in data["transactions"]
        if row["counterparty_user_id"] is not None
    )
    assert all(
        row["referrer_user_id"] in user_ids and row["referred_user_id"] in user_ids
        for row in data["referrals"]
    )


def test_small_population_is_rejected():
    import pytest

    with pytest.raises(ValueError, match="at least 238"):
        make_dataset(19, user_count=237)



def test_evolving_mule_scenario_is_optional_and_labelled():
    data = make_dataset(19, evolving_mules=True)
    scenarios = {row["scenario"] for row in data["labels"]}
    assert "evolving_mule_network" in scenarios

    rows = [
        row for row in data["transactions"]
        if row["txn_id"] in {
            label["txn_id"] for label in data["labels"]
            if label["scenario"] == "evolving_mule_network"
        }
    ]
    assert len(rows) == 6
    assert len({row["device_id"] for row in rows}) == 9
    assert len({row["payee_key"] for row in rows}) == 9


def test_base_dataset_does_not_include_evolving_mules():
    data = make_dataset(19)
    assert "evolving_mule_network" not in {
        row["scenario"] for row in data["labels"]
    }
