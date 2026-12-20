from datetime import datetime


def _timestamp(value):
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    raise ValueError("Unsupported timestamp")


def map_payledger_rows(rows):
    type_map = {
        "payment": ("payments", "pay"),
        "pay": ("payments", "pay"),
        "capture": ("payments", "pay"),
        "upi_transfer": ("upi", "upi_transfer"),
        "bill_payment": ("card_bill", "bill_pay"),
        "bill_pay": ("card_bill", "bill_pay"),
        "refund": ("payments", "reversal"),
        "reversal": ("payments", "reversal"),
    }
    mapped = []

    for row in rows:
        source_type = str(row.get("event_type") or row.get("type") or "").lower()
        if source_type not in type_map:
            continue
        product, txn_type = type_map[source_type]
        mapped.append({
            "txn_id": str(row.get("txn_id") or row.get("id")),
            "ts": _timestamp(row.get("ts") or row.get("created_at")),
            "user_id": int(row["user_id"]),
            "product": row.get("product") or product,
            "txn_type": txn_type,
            "amount": float(row.get("amount") or 0),
            "device_id": row.get("device_id"),
            "payee_key": row.get("payee_key") or row.get("beneficiary_id"),
            "counterparty_user_id": row.get("counterparty_user_id"),
            "ref_txn_id": row.get("ref_txn_id") or row.get("original_txn_id"),
            "referral_id": row.get("referral_id"),
        })
    return mapped
