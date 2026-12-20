from pathlib import Path

CASES = [
    {
        "file": "account_takeover.sql",
        "title": "Account takeover",
        "hypothesis": "A new device followed by a credential change and an outgoing payment may indicate account takeover.",
        "alternative": "A legitimate user may replace a phone and reset credentials during the same session.",
        "signals": "New device, credential-change timing, failed logins and time to first outgoing payment.",
        "control": "Step-up verification and a temporary restriction on newly added payees.",
    },
    {
        "file": "mule_network.sql",
        "title": "Mule network",
        "hypothesis": "Accounts that rapidly forward incoming funds and share devices may be coordinated mule accounts.",
        "alternative": "A household, small business or shared terminal can create legitimate device overlap and regular fund movement.",
        "signals": "Inbound and outbound value, pass-through ratio and number of accounts per device.",
        "control": "Network review and a hold on suspicious outgoing movement.",
    },
    {
        "file": "reversal_abuse.sql",
        "title": "Reversal abuse",
        "hypothesis": "Repeated reversals after reward credit may indicate exploitation of payment and reward timing.",
        "alternative": "A merchant issue or unstable payment method can cause repeated genuine reversals.",
        "signals": "Payment count, reversal ratio and rewards associated with reversed payments.",
        "control": "Review rewards credited before the reversal and hold future rewards until settlement.",
    },
    {
        "file": "referral_farming.sql",
        "title": "Referral farming",
        "hypothesis": "A referrer with many recently created accounts using the same device may be farming referral incentives.",
        "alternative": "A family or shared device can be used by several genuine customers.",
        "signals": "Referral count, shared devices and early activity by referred accounts.",
        "control": "Review the referral cluster before crediting rewards.",
    },
    {
        "file": "new_payee_burst.sql",
        "title": "New-payee burst",
        "hypothesis": "Repeated payments to a newly added payee in a short period may indicate account misuse or payee abuse.",
        "alternative": "A user may be making several legitimate transfers to a new merchant or person.",
        "signals": "Payee age, transfer count, total amount and time window.",
        "control": "Rate limit the new payee and request step-up verification.",
    },
]


def write_case_studies(connection, output_path="docs/case_studies.md"):
    root = Path(__file__).resolve().parents[1]
    sections = [
        "# Fraud investigation case studies",
        "",
        "Generated from the SQL investigations against the current synthetic dataset.",
        "These results describe the scenarios in this lab, not real-world fraud performance.",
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
            "**What would change the hypothesis:** Check for repeated activity across a later time window, compare against similar legitimate accounts and review supporting product context before applying a customer-level restriction.",
        ])

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sections) + "\n", encoding="utf-8")
    return path
