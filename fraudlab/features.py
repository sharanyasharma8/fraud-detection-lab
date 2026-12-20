from collections import defaultdict
from statistics import median

from fraudlab.network import build_network_features

SPEND_TYPES = {"pay", "upi_transfer", "bill_pay"}


def build_features(data):
    auth_events = sorted(data["auth_events"], key=lambda row: row["ts"])
    beneficiaries = sorted(data["beneficiaries"], key=lambda row: row["added_ts"])
    referrals = sorted(data["referrals"], key=lambda row: row["ts"])
    transactions = sorted(
        data["transactions"], key=lambda row: (row["ts"], row["txn_id"])
    )

    auth_by_user = defaultdict(list)
    user_devices = defaultdict(dict)
    device_users = defaultdict(dict)
    payee_first = {}
    referrals_by_user = defaultdict(list)
    referred_by = defaultdict(list)
    user_transactions = defaultdict(list)
    inbound_by_user = defaultdict(list)
    outbound_by_user = defaultdict(list)
    original_transactions = {}
    reversed_by_user = defaultdict(dict)
    rewarded_at_by_txn = defaultdict(list)

    auth_index = 0
    beneficiary_index = 0
    referral_index = 0
    results = []

    for tx in transactions:
        ts = tx["ts"]
        user_id = tx["user_id"]
        device_id = tx["device_id"]
        payee_key = tx["payee_key"]

        while auth_index < len(auth_events) and auth_events[auth_index]["ts"] < ts:
            event = auth_events[auth_index]
            auth_by_user[event["user_id"]].append(event)
            if event["device_id"]:
                user_devices[event["user_id"]].setdefault(
                    event["device_id"], event["ts"]
                )
                device_users[event["device_id"]].setdefault(
                    event["user_id"], event["ts"]
                )
            auth_index += 1

        while beneficiary_index < len(beneficiaries) and beneficiaries[beneficiary_index]["added_ts"] < ts:
            item = beneficiaries[beneficiary_index]
            payee_first.setdefault(
                (item["user_id"], item["payee_key"]), item["added_ts"]
            )
            beneficiary_index += 1

        while referral_index < len(referrals) and referrals[referral_index]["ts"] < ts:
            item = referrals[referral_index]
            referrals_by_user[item["referrer_user_id"]].append(item)
            referred_by[item["referred_user_id"]].append(item)
            referral_index += 1

        prior = user_transactions[user_id]
        prior_spend = [
            item for item in prior
            if item["txn_type"] in SPEND_TYPES and item["ts"] < ts
        ]
        recent_spend = [
            item for item in prior_spend
            if ts - 3_600 <= item["ts"] < ts
        ]
        recent_auth = auth_by_user[user_id]
        failed_logins = sum(
            item["event_type"] == "login_failed"
            and ts - 86_400 <= item["ts"] < ts
            for item in recent_auth
        )
        cred_change = any(
            item["event_type"] == "credential_change"
            and ts - 21_600 <= item["ts"] < ts
            for item in recent_auth
        )

        current_first = user_devices[user_id].get(device_id)
        other_devices = [
            first_seen
            for other_device, first_seen in user_devices[user_id].items()
            if other_device != device_id and first_seen < ts
        ]
        new_device_recent = bool(
            current_first is not None
            and current_first < ts
            and ts - current_first <= 21_600
            and other_devices
        )

        payee_added = payee_first.get((user_id, payee_key))
        new_payee = bool(
            payee_added is not None
            and payee_added < ts
            and ts - payee_added <= 86_400
        )

        prior_amounts = [item["amount"] for item in prior_spend]
        typical_amount = median(prior_amounts) if len(prior_amounts) >= 3 else 0
        amount_ratio = (
            tx["amount"] / typical_amount if typical_amount > 0 else 1.0
        )

        is_spend = tx["txn_type"] in SPEND_TYPES
        velocity = len(recent_spend) + (1 if is_spend else 0)

        known_device_users = {
            owner for owner, first_seen in device_users[device_id].items()
            if first_seen < ts
        } if device_id else set()
        shared_device_users = len(known_device_users | {user_id})

        inbound = [
            item for item in inbound_by_user[user_id]
            if ts - 1_800 <= item["ts"] < ts
        ]
        inbound_amount = sum(item["amount"] for item in inbound)
        outbound = [
            item for item in outbound_by_user[user_id]
            if ts - 1_800 <= item["ts"] < ts
        ]
        outbound_amount = sum(item["amount"] for item in outbound)
        if is_spend:
            outbound_amount += tx["amount"]
        pass_through_ratio = (
            outbound_amount / inbound_amount if inbound_amount > 0 else 0.0
        )

        reversed_count = sum(
            reversal_ts < ts
            for reversal_ts in reversed_by_user[user_id].values()
        )
        reversal_ratio = (
            reversed_count / len(prior_spend) if len(prior_spend) >= 3 else 0.0
        )

        recent_referrals = [
            item for item in referrals_by_user[user_id]
            if ts - 86_400 <= item["ts"] < ts
        ]
        referral_cluster = 0
        for link in referred_by[user_id]:
            count = sum(
                ts - 86_400 <= item["ts"] < ts
                for item in referrals_by_user[link["referrer_user_id"]]
            )
            referral_cluster = max(referral_cluster, count)

        shares_with_referrer = any(
            item["referrer_user_id"] in known_device_users
            for item in referred_by[user_id]
        )
        rewarded_payment_reversed = (
            tx["txn_type"] == "reversal"
            and any(
                reward_ts < ts
                for reward_ts in rewarded_at_by_txn.get(tx["ref_txn_id"], [])
            )
        )

        results.append({
            "txn_id": tx["txn_id"],
            "ts": ts,
            "user_id": user_id,
            "txn_type": tx["txn_type"],
            "amount": tx["amount"],
            "new_device_recent": new_device_recent,
            "failed_logins_24h": failed_logins,
            "cred_change_6h": cred_change,
            "new_payee_24h": new_payee,
            "amount_ratio": round(amount_ratio, 4),
            "velocity_1h": velocity,
            "shared_device_users": shared_device_users,
            "inbound_30m": round(inbound_amount, 2),
            "pass_through_ratio": round(pass_through_ratio, 4),
            "reversal_ratio": round(reversal_ratio, 4),
            "referrals_24h": len(recent_referrals),
            "referral_cluster_24h": referral_cluster,
            "referred_shares_device_with_referrer": shares_with_referrer,
            "rewarded_payment_reversed": rewarded_payment_reversed,
        })

        user_transactions[user_id].append(tx)
        if device_id:
            user_devices[user_id].setdefault(device_id, ts)
            device_users[device_id].setdefault(user_id, ts)
        if is_spend:
            outbound_by_user[user_id].append(tx)
            recipient = tx["counterparty_user_id"]
            if recipient is not None:
                inbound_by_user[recipient].append(tx)
        original_transactions[tx["txn_id"]] = tx
        if tx["txn_type"] == "reward_credit" and tx["ref_txn_id"]:
            rewarded_at_by_txn[tx["ref_txn_id"]].append(ts)
        if tx["txn_type"] == "reversal" and tx["ref_txn_id"]:
            original = original_transactions.get(tx["ref_txn_id"])
            if original:
                reversed_by_user[user_id].setdefault(original["txn_id"], ts)

    network_features = build_network_features(data)
    for row in results:
        row.update(network_features[row["txn_id"]])

    return results
