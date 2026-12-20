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
    assert len({row["device_id"] for row in rows}) == 6
    assert len({row["payee_key"] for row in rows}) == 6


def test_base_dataset_does_not_include_evolving_mules():
    data = make_dataset(19)
    assert "evolving_mule_network" not in {
        row["scenario"] for row in data["labels"]
    }



def test_reversal_abuse_labels_only_reversed_payment_cycles():
    data = make_dataset(19)
    transactions = {row["txn_id"]: row for row in data["transactions"]}
    labels = {row["txn_id"] for row in data["labels"]}
    start = 1_735_689_600 + 16 * 86_400

    for user_id in range(200, 204):
        scenario_rows = [
            row for row in data["labels"]
            if row["scenario"] == "reversal_abuse" and row["user_id"] == user_id
        ]
        assert len(scenario_rows) == 42

        user_rows = [
            row for row in scenario_rows
            if transactions[row["txn_id"]]["txn_type"] == "pay"
        ]
        reward_rows = [
            row for row in scenario_rows
            if transactions[row["txn_id"]]["txn_type"] == "reward_credit"
        ]
        reversal_rows = [
            row for row in scenario_rows
            if transactions[row["txn_id"]]["txn_type"] == "reversal"
        ]
        payment_ids = {row["txn_id"] for row in user_rows}
        assert len(payment_ids) == 14
        assert {transactions[row["txn_id"]]["ref_txn_id"] for row in reward_rows} == payment_ids
        assert {transactions[row["txn_id"]]["ref_txn_id"] for row in reversal_rows} == payment_ids

        for index in (14, 15):
            ts = start + index * 6 * 3_600
            payment = next(
                row for row in data["transactions"]
                if row["user_id"] == user_id
                and row["ts"] == ts
                and row["txn_type"] == "pay"
                and row["amount"] == 700 + index * 10
            )
            reward = next(
                row for row in data["transactions"]
                if row["user_id"] == user_id
                and row["ts"] == ts + 60
                and row["txn_type"] == "reward_credit"
                and row["ref_txn_id"] == payment["txn_id"]
            )
            assert payment["txn_id"] not in labels
            assert reward["txn_id"] not in labels


def test_mule_rings_use_two_shared_devices_and_include_normal_payments():
    data = make_dataset(19)
    labelled = {
        row["txn_id"] for row in data["labels"]
        if row["scenario"] == "mule_network"
    }
    mule_users = sorted({
        row["user_id"] for row in data["labels"]
        if row["scenario"] == "mule_network"
    })

    assert len(mule_users) == 12
    for ring_index in range(3):
        members = mule_users[ring_index * 4:(ring_index + 1) * 4]
        shared_devices = {
            f"mule_device_{ring_index + 1}_1",
            f"mule_device_{ring_index + 1}_2",
        }
        for user_id in members:
            logins = {
                row["device_id"] for row in data["auth_events"]
                if row["user_id"] == user_id and row["event_type"] == "login_ok"
            }
            assert shared_devices.issubset(logins)

            injected = [
                row for row in data["transactions"]
                if row["user_id"] == user_id and row["txn_id"] in labelled
            ]
            assert len(injected) == 3
            assert {row["device_id"] for row in injected}.issubset(shared_devices)

            normal = [
                row for row in data["transactions"]
                if row["user_id"] == user_id
                and row["device_id"] == f"mule_personal_device_{user_id}"
            ]
            assert len(normal) == 2
            assert all(0 < row["amount"] <= 250 for row in normal)
            assert all(row["txn_id"] not in labelled for row in normal)
