import random

BASE_TS = 1_735_689_600
DAY = 86_400
def make_dataset(seed=7, user_count=500, evolving_mules=False):
    if user_count < 238:
        raise ValueError("user_count must be at least 238")
    rng = random.Random(seed)
    data = {
        "users": [],
        "auth_events": [],
        "beneficiaries": [],
        "transactions": [],
        "referrals": [],
        "labels": [],
    }
    label_map = {}
    device_map = {}
    tx_count = 0

    def add_auth(ts, user_id, device_id, event_type):
        data["auth_events"].append({
            "ts": int(ts), "user_id": int(user_id),
            "device_id": device_id, "event_type": event_type,
        })

    def add_beneficiary(ts, user_id, payee_key):
        data["beneficiaries"].append({
            "user_id": int(user_id), "payee_key": payee_key,
            "added_ts": int(ts),
        })

    def add_tx(ts, user_id, product, txn_type, amount, device_id,
               payee_key=None, counterparty_user_id=None, ref_txn_id=None,
               referral_id=None, scenario=None):
        nonlocal tx_count
        tx_count += 1
        txn_id = f"txn_{tx_count:07d}"
        row = {
            "txn_id": txn_id, "ts": int(ts), "user_id": int(user_id),
            "product": product, "txn_type": txn_type,
            "amount": round(float(amount), 2), "device_id": device_id,
            "payee_key": payee_key, "counterparty_user_id": counterparty_user_id,
            "ref_txn_id": ref_txn_id, "referral_id": referral_id,
        }
        data["transactions"].append(row)
        if scenario:
            label_map[txn_id] = {
                "txn_id": txn_id, "user_id": int(user_id), "scenario": scenario,
            }
        return row

    for user_id in range(1, user_count + 1):
        signup_ts = BASE_TS + rng.randint(0, 5 * DAY)
        data["users"].append({"user_id": user_id, "signup_ts": signup_ts})
        device_id = (
            f"family_{(user_id - 1) // 2 + 1}"
            if user_id <= 40 else f"device_{user_id}_1"
        )
        device_map[user_id] = device_id

        for _ in range(rng.randint(8, 13)):
            login_ts = signup_ts + rng.randint(0, 29 * DAY)
            add_auth(login_ts, user_id, device_id, "login_ok")
            if rng.random() < 0.025:
                add_auth(login_ts - rng.randint(60, 600), user_id,
                         device_id, "login_failed")

        for index in range(2):
            add_beneficiary(signup_ts + index * DAY, user_id,
                            f"payee_{user_id}_{index + 1}")

        for _ in range(rng.randint(9, 15)):
            ts = signup_ts + rng.randint(2 * DAY, 29 * DAY)
            amount = min(35_000, max(80, rng.lognormvariate(7.7, 0.75)))
            product, txn_type = rng.choice([
                ("payments", "pay"),
                ("upi", "upi_transfer"),
                ("card_bill", "bill_pay"),
            ])
            payee = f"payee_{user_id}_{rng.randint(1, 2)}"
            counterparty = rng.randint(1, user_count) if rng.random() < 0.08 else None
            if counterparty == user_id:
                counterparty = None
            tx = add_tx(ts, user_id, product, txn_type, amount,
                        device_id, payee, counterparty)
            if amount >= 5_000 and rng.random() < 0.18:
                add_tx(ts + 45, user_id, "rewards", "reward_credit",
                       amount * 0.01, device_id, payee, ref_txn_id=tx["txn_id"])
            if rng.random() < 0.012:
                add_tx(ts + rng.randint(2, 8) * 3_600, user_id, product,
                       "reversal", amount, device_id, payee,
                       ref_txn_id=tx["txn_id"])

    # Second devices
    for user_id in range(50, min(60, user_count) + 1):
        ts = BASE_TS + 17 * DAY
        device_id = f"device_{user_id}_2"
        add_auth(ts, user_id, device_id, "login_ok")
        add_tx(ts + 900, user_id, "upi", "upi_transfer", 900,
               device_id, f"payee_{user_id}_1")

    # Password resets
    for user_id in range(60, min(65, user_count) + 1):
        ts = BASE_TS + 20 * DAY
        device_id = device_map[user_id]
        for offset in (0, 120, 240):
            add_auth(ts + offset, user_id, device_id, "login_failed")
        add_auth(ts + 300, user_id, device_id, "credential_change")
        add_tx(ts + 900, user_id, "payments", "pay", 1_100,
               device_id, f"payee_{user_id}_1")

    # Large purchases
    for user_id in range(65, min(70, user_count) + 1):
        add_tx(BASE_TS + 22 * DAY, user_id, "card_bill", "bill_pay",
               18_000, device_map[user_id], f"payee_{user_id}_1")

    # Bulk payments
    for user_id in range(70, min(75, user_count) + 1):
        ts = BASE_TS + 23 * DAY
        payee = f"bulk_payee_{user_id}"
        add_beneficiary(ts, user_id, payee)
        for index in range(3):
            add_tx(ts + (index + 1) * 600, user_id, "upi", "upi_transfer",
                   500 + index * 100, device_map[user_id], payee)

    # Reversals
    for user_id in range(75, min(78, user_count) + 1):
        device_id = device_map[user_id]
        base = BASE_TS + 4 * DAY
        for index in range(5):
            tx = add_tx(base + index * DAY, user_id, "payments", "pay",
                        800 + index * 20, device_id, f"payee_{user_id}_1")
            if index < 2:
                add_tx(base + index * DAY + 4 * 3_600, user_id,
                       "payments", "reversal", tx["amount"], device_id,
                       f"payee_{user_id}_1", ref_txn_id=tx["txn_id"])
        add_tx(base + 6 * DAY, user_id, "payments", "pay", 950,
               device_id, f"payee_{user_id}_1")

    # Account takeover
    for user_id in range(100, min(108, user_count) + 1):
        ts = BASE_TS + 25 * DAY + rng.randint(0, 3 * 3_600)
        new_device = f"takeover_{user_id}"
        if user_id % 4 != 0:
            for offset in (0, 120, 240):
                add_auth(ts + offset, user_id, new_device, "login_failed")
        add_auth(ts + 300, user_id, new_device, "login_ok")
        add_auth(ts + 420, user_id, new_device, "credential_change")
        payee = f"takeover_payee_{user_id}"
        add_beneficiary(ts + 480, user_id, payee)
        add_tx(ts + 600, user_id, "upi", "upi_transfer", 12_000,
               new_device, payee, scenario="account_takeover")
        add_tx(ts + 1_200, user_id, "upi", "upi_transfer", 8_000,
               new_device, payee, scenario="account_takeover")

    # Reversal abuse
    for user_id in range(200, min(203, user_count) + 1):
        device_id = device_map[user_id]
        start = BASE_TS + 16 * DAY
        for index in range(16):
            ts = start + index * 6 * 3_600
            scenario = "reversal_abuse" if index < 14 else None
            tx = add_tx(ts, user_id, "payments", "pay", 700 + index * 10,
                        device_id, f"payee_{user_id}_1", scenario=scenario)
            reward = add_tx(ts + 60, user_id, "rewards", "reward_credit",
                            7 + index * 0.1, device_id,
                            f"payee_{user_id}_1", ref_txn_id=tx["txn_id"],
                            scenario=scenario)
            if index < 14:
                add_tx(ts + 3 * 3_600, user_id, "payments", "reversal",
                       tx["amount"], device_id, f"payee_{user_id}_1",
                       ref_txn_id=tx["txn_id"], scenario="reversal_abuse")

    # Mule networks
    mule_users = []
    next_user = user_count + 1
    for ring in range(3):
        members = list(range(next_user, next_user + 4))
        next_user += 4
        mule_users.extend(members)
        device_ids = [
            f"mule_device_{ring + 1}_1",
            f"mule_device_{ring + 1}_2",
        ]
        cashout = f"cashout_{ring + 1}"
        for user_id in members:
            data["users"].append({
                "user_id": user_id, "signup_ts": BASE_TS + 24 * DAY,
            })
            for device_id in device_ids:
                add_auth(BASE_TS + 24 * DAY, user_id, device_id, "login_ok")
        for member_index, user_id in enumerate(members):
            for index in range(3):
                ts = BASE_TS + 25 * DAY + index * 1_200 + member_index * 30
                victim_id = 1 + (ring * 4 + member_index + index) % user_count
                inbound = 2_000 + 200 * index
                add_tx(ts, victim_id, "upi", "upi_transfer", inbound,
                       device_map.get(victim_id, f"device_{victim_id}_1"),
                       f"mule_{user_id}", user_id)
                add_tx(ts + 120, user_id, "upi", "upi_transfer",
                       inbound * 0.9, device_ids[member_index % 2], cashout,
                       scenario="mule_network")

    # Referral farming
    farm_users = []
    for ring in range(3):
        referrer = next_user
        next_user += 1
        device_id = f"referral_device_{ring + 1}"
        signup_ts = BASE_TS + 26 * DAY
        data["users"].append({"user_id": referrer, "signup_ts": signup_ts})
        add_auth(signup_ts, referrer, device_id, "login_ok")
        farm_users.append(referrer)
        for index in range(8):
            referred = next_user
            next_user += 1
            referral_id = f"ref_{ring + 1}_{index + 1}"
            ts = signup_ts + index * 600
            data["users"].append({"user_id": referred, "signup_ts": ts})
            farm_users.append(referred)
            data["referrals"].append({
                "referral_id": referral_id,
                "referrer_user_id": referrer,
                "referred_user_id": referred,
                "ts": ts,
            })
            add_auth(ts + 30, referred, device_id, "login_ok")
            add_tx(ts + 120, referred, "payments", "pay", 10,
                   device_id, f"payee_{referred}_1", referral_id=referral_id)

    for tx in data["transactions"]:
        if tx["user_id"] in farm_users and tx["txn_id"] not in label_map:
            label_map[tx["txn_id"]] = {
                "txn_id": tx["txn_id"], "user_id": tx["user_id"],
                "scenario": "referral_farming",
            }

    # Evolving mules
    if evolving_mules:
        for ring in range(3):
            members = list(range(next_user, next_user + 4))
            next_user += 4
            base = BASE_TS + 28 * DAY + ring * 3_600
            devices = {
                user_id: f"evolved_device_{user_id}" for user_id in members
            }
            for user_id in members:
                data["users"].append({
                    "user_id": user_id, "signup_ts": base - 120,
                })
                add_auth(base - 60, user_id, devices[user_id], "login_ok")

            victim_id = 1 + ring
            balance = 6_000.0
            add_tx(
                base, victim_id, "upi", "upi_transfer", balance,
                device_map[victim_id], f"evolved_in_{members[0]}",
                members[0],
            )

            for index in range(3):
                amount = round(balance * 0.55, 2)
                scenario = "evolving_mule_network" if index >= 2 else None
                add_tx(
                    base + 120 + index * 300,
                    members[index], "upi", "upi_transfer", amount,
                    devices[members[index]], f"evolved_route_{members[index]}",
                    members[index + 1], scenario=scenario,
                )
                balance = amount

            add_tx(
                base + 1_020, members[-1], "upi", "upi_transfer",
                round(balance * 0.55, 2), devices[members[-1]],
                f"evolved_cashout_{members[-1]}",
                scenario="evolving_mule_network",
            )

    # New payees
    for user_id in range(230, min(238, user_count) + 1):
        ts = BASE_TS + 27 * DAY + rng.randint(0, 3_600)
        payee = f"new_payee_{user_id}"
        add_beneficiary(ts, user_id, payee)
        for index in range(6):
            add_tx(ts + (index + 1) * 300, user_id, "upi", "upi_transfer",
                   rng.randint(300, 1_200), device_map[user_id], payee,
                   scenario="new_payee_burst")

    # Normal activity from mule accounts
    for user_id in mule_users:
        device_id = f"mule_personal_device_{user_id}"
        ts = BASE_TS + 28 * DAY
        add_auth(ts, user_id, device_id, "login_ok")
        payee = f"mule_personal_payee_{user_id}"
        add_tx(ts + 600, user_id, "upi", "upi_transfer", 180,
               device_id, payee)
        add_tx(ts + 1_200, user_id, "upi", "upi_transfer", 240,
               device_id, payee)

    data["labels"] = list(label_map.values())
    for key in ("auth_events", "beneficiaries", "transactions", "referrals"):
        data[key].sort(key=lambda row: (row.get("ts", row.get("added_ts", 0)),
                                       row.get("user_id", 0)))
    return data
