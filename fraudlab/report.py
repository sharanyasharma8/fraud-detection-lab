from pathlib import Path

CASES = [
    {
        "file": "account_takeover.sql",
        "title": "Account takeover",
        "hypothesis": "A new device followed by a credential change and an outgoing payment may indicate account takeover.",
        "alternative": "A legitimate user may replace a phone and reset credentials during the same session.",
        "signals": "New device, credential-change timing, failed logins and time to first outgoing payment.",
        "rule": "Find a device with a successful login after a successful login from another device, then match a credential change and an outgoing payment within the query's one-hour windows.",
        "control": "Step-up verification and a temporary restriction on newly added payees.",
        "challenge": "A confirmed device replacement and normal post-reset activity would weaken this hypothesis.",
    },
    {
        "file": "mule_network.sql",
        "title": "Mule network",
        "hypothesis": "Accounts that rapidly forward incoming funds and share devices may be coordinated mule accounts.",
        "alternative": "A household, small business or shared terminal can create legitimate device overlap and regular fund movement.",
        "signals": "Inbound and outbound value, pass-through ratio and number of accounts per device.",
        "rule": "For each outgoing payment, compare prior 30-minute inbound funds with prior outbound funds plus the current payment. Return activity with a pass-through ratio of at least 0.7 when at least four users logged into the transaction device before it.",
        "control": "Network review and a hold on suspicious outgoing movement.",
        "challenge": "Legitimate shared-business or household accounts with stable fund movement and clear counterparties would weaken this hypothesis.",
    },
    {
        "file": "reversal_abuse.sql",
        "title": "Reversal abuse",
        "hypothesis": "Rewards credited before a payment reversal may indicate settlement-timing abuse.",
        "alternative": "A merchant issue or unstable payment method can cause repeated genuine reversals.",
        "signals": "Payment count, reversal ratio and rewards credited before reversed payments.",
        "rule": "Return users with at least five spend payments and a reversal ratio of 0.4 or higher. For linked reversed payments, total rewards credited before the reversal.",
        "control": "Review rewards credited before the reversal and hold future rewards until settlement.",
        "challenge": "A confirmed payment-system or merchant outage that explains the reversal sequence would weaken this hypothesis.",
    },
    {
        "file": "referral_farming.sql",
        "title": "Referral farming",
        "hypothesis": "A burst of referrals sharing devices within two hours may indicate incentive farming.",
        "alternative": "A family or shared device can be used by several genuine customers.",
        "signals": "Referral count in a two-hour window, shared devices and early activity by referred accounts.",
        "rule": "Return referrers with at least five referrals in a rolling two-hour window when a referred account logs in within two hours on a device that also has a successful login recorded for the referrer.",
        "control": "Review the referral cluster before crediting rewards.",
        "challenge": "Verified distinct customers with independent payment activity would weaken this hypothesis; shared devices alone should not trigger an account block.",
    },
    {
        "file": "evolving_mule_network.sql",
        "title": "Evolving mule network",
        "hypothesis": "A short chain of transfers across several accounts may indicate a coordinated mule ring.",
        "alternative": "Legitimate marketplaces or multi-party payments can also produce transfer chains.",
        "signals": "Distinct accounts, consecutive transfers, transaction direction and completion time.",
        "rule": "Match three consecutive account-to-account transfers along a four-account path. Each transfer must follow the previous transfer, the full path must finish within 30 minutes and no account may repeat.",
        "control": "Queue connected accounts for a network investigation; do not block on connectivity alone.",
        "challenge": "A known marketplace or business payment flow with stable counterparties would weaken this hypothesis.",
    },
    {
        "file": "new_payee_burst.sql",
        "title": "New-payee burst",
        "hypothesis": "Repeated payments to a newly added payee in a short period may indicate account misuse or payee abuse.",
        "alternative": "A user may be making several legitimate transfers to a new merchant or person.",
        "signals": "Payee age, transfer count, total amount and time window.",
        "rule": "Group outgoing payments to a beneficiary added within the same one-hour window and return payees with at least four transfers.",
        "control": "Rate limit the new payee and request step-up verification.",
        "challenge": "A known merchant relationship and similar normal bulk-payment behaviour would weaken this hypothesis.",
    },
]


def write_case_studies(connection, output_path="docs/case_studies.md", seed=None):
    root = Path(__file__).resolve().parents[1]
    sections = [
        "# Fraud investigation case studies",
        "",
        (
            f"Generated by the SQL investigations using seed {seed}."
            if seed is not None
            else "Generated by the SQL investigations against the selected synthetic dataset."
        ),
        "These results describe the scenarios in this lab, not real-world fraud performance.",
        "The queries use event tables only and do not use evaluation labels.",
    ]

    for case in CASES:
        query = (root / "sql" / case["file"]).read_text(encoding="utf-8")
        rows = [dict(row) for row in connection.execute(query).fetchall()]
        sections.extend([
            "",
            f"## {case['title']}",
            "",
            f"**Hypothesis:** {case['hypothesis']}",
            "",
            f"**Legitimate alternative:** {case['alternative']}",
            "",
            f"**Signals:** {case['signals']}",
            "",
            f"**Rule:** {case['rule']}",
            "",
            f"**Suggested control:** {case['control']}",
            "",
            f"**Query results:** {len(rows)} rows",
            "",
        ])
        if rows:
            columns = list(rows[0])
            sections.append("| " + " | ".join(columns) + " |")
            sections.append("| " + " | ".join("---" for _ in columns) + " |")
            for row in rows[:5]:
                values = [str(row[column]).replace("|", "\\|") for column in columns]
                sections.append("| " + " | ".join(values) + " |")
        else:
            sections.append("No matching rows were returned for this seed.")
        sections.extend([
            "",
            f"**What would change the hypothesis:** {case['challenge']}",
        ])

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sections) + "\n", encoding="utf-8")
    return path
