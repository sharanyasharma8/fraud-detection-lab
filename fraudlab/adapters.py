from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import math


SPEND_EVENTS = {
    "payment": ("payments", "pay", 1),
    "pay": ("payments", "pay", 1),
    "capture": ("payments", "pay", 2),
    "upi_transfer": ("upi", "upi_transfer", 1),
    "bill_payment": ("card_bill", "bill_pay", 1),
    "bill_pay": ("card_bill", "bill_pay", 1),
}
REVERSAL_EVENTS = {
    "refund": ("payments", "reversal"),
    "reversal": ("payments", "reversal"),
}
VALID_PRODUCTS = {"payments", "upi", "card_bill", "rewards"}
SUCCESS_STATUSES = {
    "success", "successful", "succeeded", "completed", "captured",
    "settled", "paid", "processed", "refunded", "reversed",
}


def _first_value(row, keys):
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return value
    return None


def _required_id(row, keys, description):
    value = _first_value(row, keys)
    if isinstance(value, bool):
        raise ValueError(f"{description} must be a non-empty identifier")
    if value is None:
        raise ValueError(f"{description} is required")
    result = str(value).strip()
    if not result:
        raise ValueError(f"{description} is required")
    return result


def _optional_id(row, keys, description):
    value = _first_value(row, keys)
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{description} must be a valid identifier")
    result = str(value).strip()
    return result or None


def _user_id(value, description):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{description} must be an integer")
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{description} must be an integer") from exc
    if isinstance(value, (float, Decimal)):
        try:
            if not math.isfinite(float(value)) or not float(value).is_integer():
                raise ValueError(f"{description} must be an integer")
        except OverflowError as exc:
            raise ValueError(f"{description} must be an integer") from exc
    if result < 0:
        raise ValueError(f"{description} must not be negative")
    return result


def _timestamp(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("Event timestamp is required")

    if isinstance(value, datetime):
        stamp = value
    elif isinstance(value, (int, float, Decimal)):
        if not math.isfinite(float(value)):
            raise ValueError("Event timestamp must be finite")
        return int(value)
    elif isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Event timestamp must be Unix seconds or ISO 8601") from exc
    else:
        raise ValueError("Event timestamp must be Unix seconds or ISO 8601")

    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return int(stamp.timestamp())


def _amount(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("Event amount must be a positive finite number")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Event amount must be a positive finite number") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Event amount must be a positive finite number")
    result = float(amount)
    if not math.isfinite(result):
        raise ValueError("Event amount is outside the supported numeric range")
    return result


def _product(row, default):
    value = _first_value(row, ("product",))
    if value is None:
        return default, False
    if isinstance(value, bool):
        raise ValueError("Product must be one of payments, upi, card_bill or rewards")
    result = str(value).strip().lower()
    if result not in VALID_PRODUCTS:
        raise ValueError(
            "Product must be one of payments, upi, card_bill or rewards"
        )
    return result, True


def _check_status(row):
    value = _first_value(row, ("status",))
    if value is None:
        return
    if not isinstance(value, str) or value.strip().lower() not in SUCCESS_STATUSES:
        raise ValueError(
            "Only successful, completed or settled PayLedger events can be mapped"
        )


def map_payledger_rows(rows, strict=True):
    """Map a batch of finalized PayLedger lifecycle events to fraudlab transactions.

    Supported event types are payment, pay, capture, upi_transfer, bill_payment,
    bill_pay, refund and reversal. Unknown event types raise by default. Set
    strict=False only when the input intentionally includes unrelated event types.
    """
    if isinstance(rows, (str, bytes, Mapping)) or rows is None:
        raise ValueError("rows must be an iterable of event dictionaries")
    if not isinstance(strict, bool):
        raise ValueError("strict must be a boolean")

    mapped = {}
    priorities = {}
    explicit_products = {}

    for index, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            raise ValueError(f"Event {index} must be a dictionary")

        raw_type = _first_value(row, ("event_type", "type"))
        if not isinstance(raw_type, str):
            raise ValueError(f"Event {index} needs an event_type or type")
        source_type = raw_type.strip().lower().replace("-", "_").replace(" ", "_")

        if source_type not in SPEND_EVENTS and source_type not in REVERSAL_EVENTS:
            if strict:
                raise ValueError(f"Unsupported PayLedger event type: {source_type}")
            continue

        _check_status(row)

        if source_type in SPEND_EVENTS:
            default_product, txn_type, event_priority = SPEND_EVENTS[source_type]
            txn_id = _required_id(
                row, ("transaction_id", "txn_id", "id"),
                "Payment and capture transaction ID",
            )
            key = ("spend", txn_id)
            existing = mapped.get(key)
            if existing is not None and event_priority < priorities[key]:
                continue
            product, product_is_explicit = _product(row, default_product)
            original_id = None
        else:
            default_product, txn_type = REVERSAL_EVENTS[source_type]
            txn_id = _required_id(
                row, ("event_id", "refund_id", "reversal_id", "txn_id", "id"),
                "Refund and reversal event ID",
            )
            key = ("event", txn_id)
            existing = mapped.get(key)
            event_priority = 1
            product, product_is_explicit = _product(row, default_product)
            original_id = _required_id(
                row,
                ("original_txn_id", "ref_txn_id", "original_transaction_id", "payment_id"),
                "Refund and reversal original payment ID",
            )

        user_value = row.get("user_id")
        if user_value is None:
            raise ValueError("Event user_id is required")
        user_id = _user_id(user_value, "Event user_id")
        timestamp = _first_value(row, ("ts", "created_at", "timestamp"))
        amount_value = row.get("amount")
        if amount_value is None:
            raise ValueError("Event amount is required")

        counterparty_value = row.get("counterparty_user_id")
        counterparty_user_id = (
            None if counterparty_value is None
            else _user_id(counterparty_value, "counterparty_user_id")
        )

        if (
            existing is not None
            and event_priority > priorities[key]
            and source_type == "capture"
        ):
            if user_id != existing["user_id"]:
                raise ValueError("Capture user_id must match the original payment")
            if (
                product_is_explicit
                and explicit_products[key]
                and product != existing["product"]
            ):
                raise ValueError("Capture product must match the original payment")
            if not product_is_explicit:
                product = existing["product"]

        transaction = {
            "txn_id": txn_id,
            "ts": _timestamp(timestamp),
            "user_id": user_id,
            "product": product,
            "txn_type": txn_type,
            "amount": _amount(amount_value),
            "device_id": _optional_id(row, ("device_id",), "device_id"),
            "payee_key": _optional_id(
                row, ("payee_key", "beneficiary_id"), "payee_key"
            ),
            "counterparty_user_id": counterparty_user_id,
            "ref_txn_id": original_id,
            "referral_id": _optional_id(row, ("referral_id",), "referral_id"),
        }

        if existing is not None:
            if event_priority == priorities[key]:
                if transaction == existing:
                    continue
                raise ValueError(
                    f"Conflicting duplicate PayLedger event for transaction {txn_id}"
                )
            if event_priority < priorities[key]:
                continue

        mapped[key] = transaction
        priorities[key] = event_priority
        explicit_products[key] = product_is_explicit

    for key, transaction in mapped.items():
        if transaction["txn_type"] != "reversal":
            continue
        original = mapped.get(("spend", transaction["ref_txn_id"]))
        if original is None:
            continue
        if transaction["user_id"] != original["user_id"]:
            raise ValueError("Refund user_id must match the original payment")
        if explicit_products[key]:
            if transaction["product"] != original["product"]:
                raise ValueError("Refund product must match the original payment")
        else:
            transaction["product"] = original["product"]

    result = sorted(mapped.values(), key=lambda row: (row["ts"], row["txn_id"]))
    transaction_ids = [row["txn_id"] for row in result]
    if len(transaction_ids) != len(set(transaction_ids)):
        raise ValueError(
            "Mapped transaction IDs must be unique; reversal event IDs must differ "
            "from payment transaction IDs"
        )
    return result
