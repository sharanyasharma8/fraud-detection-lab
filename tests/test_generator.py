from fraudlab.generator import make_dataset


def test_generator_is_deterministic():
    assert make_dataset(13, user_count=80) == make_dataset(13, user_count=80)


def test_generator_changes_with_seed():
    assert make_dataset(13, user_count=80) != make_dataset(14, user_count=80)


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
