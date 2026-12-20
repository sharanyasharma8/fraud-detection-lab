from datetime import datetime, timezone


def _timestamp(value):
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return int(stamp.timestamp())
    raise ValueError("Unsupported timestamp")


def map_payledger_rows(rows):
    spend_types = {
        "payment": 1,
        "pay": 1,
        "capture": 2,
    }
    other_types = {
        "upi_transfer": ("upi", "upi_transfer"),
        "bill_payment": ("card_bill", "bill_pay"),
        "bill_pay": ("card_bill", "bill_pay"),
        "refund": ("payments", "reversal"),
        "reversal": ("payments", "reversal"),
    }
    mapped = {}
    priority = {}

    for row in rows:
        source_type = str(row.get("event_type") or row.get("type") or "").lower()
        if source_type not in spend_types and source_type not in other_types:
            continue

        if source_type in spend_types:
            txn_id = row.get("transaction_id") or row.get("txn_id") or row.get("id")
            if txn_id is None:
                raise ValueError("Payment and capture rows need a transaction ID")
            txn_id = str(txn_id)
            key = ("spend", txn_id)
            event_priority = spend_types[source_type]
            if key in mapped and event_priority < priority[key]:
                continue
            product, txn_type = row.get("product") or "payments", "pay"
            priority[key] = event_priority
        else:
            txn_id = row.get("txn_id") or row.get("id")
            if txn_id is None:
                raise ValueError("Refund and reversal rows need an event ID")
            txn_id = str(txn_id)
            key = ("event", txn_id)
            product, txn_type = other_types[source_type]
            if key in mapped:
                continue

        timestamp = row.get("ts")
        if timestamp is None:
            timestamp = row.get("created_at")
        if timestamp is None:
            raise ValueError("Event timestamp is required")

        if "user_id" not in row or "amount" not in row:
            raise ValueError("Event user_id and amount are required")
        amount = float(row["amount"])
        if amount <= 0:
            raise ValueError("Event amount must be positive")
        original_id = row.get("ref_txn_id") or row.get("original_txn_id")
        if txn_type == "reversal" and not original_id:
            raise ValueError("Refund and reversal rows need the original payment ID")

        mapped[key] = {
            "txn_id": txn_id,
            "ts": _timestamp(timestamp),
            "user_id": int(row["user_id"]),
            "product": row.get("product") or product,
            "txn_type": txn_type,
            "amount": amount,
            "device_id": row.get("device_id"),
            "payee_key": row.get("payee_key") or row.get("beneficiary_id"),
            "counterparty_user_id": row.get("counterparty_user_id"),
            "ref_txn_id": original_id,
            "referral_id": row.get("referral_id"),
        }

    return list(mapped.values())
