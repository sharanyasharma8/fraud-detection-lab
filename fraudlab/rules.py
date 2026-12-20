SPEND_TYPES = {"pay", "upi_transfer", "bill_pay"}

RULES_V1 = (
    ("NEW_DEVICE", 15, "Step-up verification"),
    ("HIGH_AMOUNT", 15, "Review unusual amount"),
    ("FAILED_LOGINS", 10, "Verify account access"),
    ("CRED_CHANGE", 15, "Restrict sensitive activity"),
    ("NEW_PAYEE", 15, "Temporarily restrict new payee"),
    ("ATO_SEQUENCE", 30, "Step-up verification and restrict payee"),
    ("PAYEE_VELOCITY", 35, "Rate limit transfers"),
    ("SHARED_DEVICE", 40, "Review linked accounts"),
    ("PASS_THROUGH", 60, "Review fund movement"),
    ("REVERSAL_RATIO", 55, "Hold rewards until settlement"),
    ("REWARDED_REVERSAL", 60, "Review rewards credited before reversal"),
    ("REFERRAL_CLUSTER", 70, "Review referral cluster"),
)

RULES_V2 = RULES_V1 + (
    ("COORDINATED_NETWORK", 55, "Review linked transfer chain"),
)

RULE_VERSIONS = {
    "v1": RULES_V1,
    "v2": RULES_V2,
}
RULES = RULES_V2


def score_transaction(features, version="v2"):
    if not isinstance(version, str) or version not in RULE_VERSIONS:
        raise ValueError("Unknown rule version")

    rules = RULE_VERSIONS[version]
    weights = {code: weight for code, weight, _ in rules}
    controls = {code: control for code, _, control in rules}
    reasons = []
    is_spend = features.get("txn_type") in SPEND_TYPES

    if is_spend and features.get("new_device_recent"):
        reasons.append("NEW_DEVICE")
    if is_spend and features.get("amount_ratio", 1) >= 3:
        reasons.append("HIGH_AMOUNT")
    if is_spend and features.get("failed_logins_24h", 0) >= 3:
        reasons.append("FAILED_LOGINS")
    if is_spend and features.get("cred_change_6h"):
        reasons.append("CRED_CHANGE")
    if is_spend and features.get("new_payee_24h"):
        reasons.append("NEW_PAYEE")
    if is_spend and features.get("new_device_recent") and features.get("cred_change_6h"):
        reasons.append("ATO_SEQUENCE")
    if is_spend and features.get("new_payee_24h") and features.get("velocity_1h", 0) >= 4:
        reasons.append("PAYEE_VELOCITY")
    if features.get("shared_device_users", 1) >= 4:
        reasons.append("SHARED_DEVICE")
    if is_spend and features.get("pass_through_ratio", 0) >= 0.7:
        reasons.append("PASS_THROUGH")
    if features.get("reversal_ratio", 0) >= 0.4:
        reasons.append("REVERSAL_RATIO")
    if features.get("rewarded_payment_reversed"):
        reasons.append("REWARDED_REVERSAL")
    if (
        "COORDINATED_NETWORK" in weights
        and is_spend
        and features.get("network_component_size", 1) >= 4
        and features.get("network_transfer_links_30m", 0) >= 3
        and 0.25 <= features.get("pass_through_ratio", 0) < 0.7
    ):
        reasons.append("COORDINATED_NETWORK")
    if (
        features.get("referrals_24h", 0) >= 5
        or features.get("referral_cluster_24h", 0) >= 5
        or features.get("referred_shares_device_with_referrer")
    ):
        reasons.append("REFERRAL_CLUSTER")

    score = min(100, sum(weights[code] for code in reasons))
    ordered = sorted(reasons, key=lambda code: weights[code], reverse=True)
    return {
        "txn_id": features["txn_id"],
        "score": score,
        "reasons": ordered,
        "controls": [controls[code] for code in ordered],
        "rule_version": version,
    }
