from decimal import Decimal

import pytest

from fraudlab.adapters import _timestamp, map_payledger_rows

def payment(**overrides):
    row = {
        "id": "payment-event-1",
        "transaction_id": "payment-1",
        "created_at": "2025-01-01T00:00:00+00:00",
        "user_id": 5,
        "type": "payment",
        "amount": 500,
    }
    row.update(overrides)
    return row

def refund(**overrides):
    row = {
        "id": "refund-event-1",
        "original_txn_id": "payment-1",
        "created_at": "2025-01-01T01:00:00+00:00",
        "user_id": 5,
        "type": "refund",
        "amount": 125,
    }
    row.update(overrides)
    return row

def test_maps_payment_capture_and_refund_once():
    rows = map_payledger_rows([
        payment(),
        payment(
            id="capture-event-1",
            type="capture",
            created_at="2025-01-01T00:01:00+00:00",
        ),
        refund(),
    ])

    assert len(rows) == 2
    captured = next(row for row in rows if row["txn_type"] == "pay")
    mapped_refund = next(row for row in rows if row["txn_type"] == "reversal")
    assert captured["txn_id"] == "payment-1"
    assert captured["ts"] == _timestamp("2025-01-01T00:01:00+00:00")
    assert mapped_refund["txn_id"] == "refund-event-1"
    assert mapped_refund["ref_txn_id"] == "payment-1"
    assert mapped_refund["amount"] == 125.0

def test_capture_takes_precedence_even_when_it_arrives_first():
    rows = map_payledger_rows([
        payment(id="capture-event-1", type="capture"),
        payment(type="payment"),
    ])
    assert len(rows) == 1
    assert rows[0]["ts"] == _timestamp("2025-01-01T00:00:00+00:00")

def test_capture_inherits_payment_product_when_omitted():
    rows = map_payledger_rows([
        payment(type="payment", product="upi"),
        payment(type="capture", id="capture-event-1", product=None),
    ])
    assert len(rows) == 1
    assert rows[0]["product"] == "upi"

def test_capture_can_supply_a_product_missing_from_payment():
    rows = map_payledger_rows([
        payment(type="payment"),
        payment(type="capture", id="capture-event-1", product="upi"),
    ])
    assert rows[0]["product"] == "upi"


def test_capture_cannot_change_payment_owner_or_product():
    with pytest.raises(ValueError, match="user_id must match"):
        map_payledger_rows([
            payment(type="payment"),
            payment(type="capture", id="capture-event-1", user_id=9),
        ])
    with pytest.raises(ValueError, match="product must match"):
        map_payledger_rows([
            payment(type="payment", product="upi"),
            payment(type="capture", id="capture-event-1", product="payments"),
        ])

def test_exact_duplicate_events_are_ignored():
    row = payment()
    assert map_payledger_rows([row, dict(row)]) == map_payledger_rows([row])

def test_conflicting_duplicate_captures_are_rejected():
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        map_payledger_rows([
            payment(type="capture"),
            payment(
                id="capture-event-2",
                type="capture",
                amount=250,
                created_at="2025-01-01T00:02:00+00:00",
            ),
        ])

def test_maps_upi_and_bill_payment_events():
    rows = map_payledger_rows([
        payment(type="upi_transfer", id="upi-1", transaction_id=None, product=None),
        payment(type="bill_payment", id="bill-1", transaction_id=None, product=None),
    ])
    by_id = {row["txn_id"]: row for row in rows}
    assert by_id["upi-1"]["product"] == "upi"
    assert by_id["upi-1"]["txn_type"] == "upi_transfer"
    assert by_id["bill-1"]["product"] == "card_bill"
    assert by_id["bill-1"]["txn_type"] == "bill_pay"

def test_refund_inherits_original_product_when_available():
    rows = map_payledger_rows([
        payment(type="upi_transfer", product="upi"),
        refund(),
    ])
    mapped_refund = next(row for row in rows if row["txn_type"] == "reversal")
    assert mapped_refund["product"] == "upi"


def test_refund_owner_and_product_must_match_original_payment():
    with pytest.raises(ValueError, match="user_id must match"):
        map_payledger_rows([payment(), refund(user_id=9)])
    with pytest.raises(ValueError, match="product must match"):
        map_payledger_rows([
            payment(type="upi_transfer", product="upi"),
            refund(product="payments"),
        ])

def test_optional_transaction_fields_are_preserved():
    row = payment(
        device_id="device-5",
        beneficiary_id="payee-9",
        counterparty_user_id=8,
        referral_id="ref-2",
    )
    mapped = map_payledger_rows([row])[0]
    assert mapped["device_id"] == "device-5"
    assert mapped["payee_key"] == "payee-9"
    assert mapped["counterparty_user_id"] == 8
    assert mapped["referral_id"] == "ref-2"

def test_success_status_is_required_when_status_is_present():
    assert len(map_payledger_rows([payment(status="succeeded")])) == 1
    with pytest.raises(ValueError, match="Only successful"):
        map_payledger_rows([payment(status="failed")])

def test_unknown_event_types_fail_closed_by_default():
    with pytest.raises(ValueError, match="Unsupported PayLedger event type"):
        map_payledger_rows([payment(type="payment_authorized")])
    assert map_payledger_rows(
        [payment(type="payment_authorized")], strict=False
    ) == []

@pytest.mark.parametrize("value", [None, True, float("inf"), float("nan"), "not-a-time"])
def test_invalid_timestamps_are_rejected(value):
    with pytest.raises(ValueError):
        _timestamp(value)

def test_naive_timestamps_are_treated_as_utc():
    assert _timestamp("2025-01-01T00:00:00") == _timestamp(
        "2025-01-01T00:00:00+00:00"
    )

@pytest.mark.parametrize("amount", [0, -1, True, float("inf"), float("nan"), "bad"])
def test_invalid_amounts_are_rejected(amount):
    with pytest.raises(ValueError, match="amount"):
        map_payledger_rows([payment(amount=amount)])

@pytest.mark.parametrize("user_id", [None, True, 2.5, Decimal("2.5"), -1, "not-an-id"])
def test_invalid_user_ids_are_rejected(user_id):
    with pytest.raises(ValueError, match="user_id"):
        map_payledger_rows([payment(user_id=user_id)])

def test_payment_requires_a_transaction_identifier():
    with pytest.raises(ValueError, match="transaction ID"):
        map_payledger_rows([payment(transaction_id=None, txn_id=None, id=None)])


def test_refund_event_id_must_not_collide_with_payment_id():
    with pytest.raises(ValueError, match="Mapped transaction IDs must be unique"):
        map_payledger_rows([
            payment(),
            refund(id="payment-1"),
        ])

def test_refund_requires_its_own_id_and_original_payment_reference():
    with pytest.raises(ValueError, match="original payment ID"):
        map_payledger_rows([refund(original_txn_id=None)])

def test_mapped_rows_load_into_the_project_sqlite_schema(tmp_path):
    from fraudlab.db import connect, load_data

    transactions = map_payledger_rows([
        payment(device_id="device-5", beneficiary_id="payee-9"),
        refund(),
    ])
    data = {
        "users": [{"user_id": 5, "signup_ts": 1}],
        "auth_events": [],
        "beneficiaries": [],
        "transactions": transactions,
        "referrals": [],
        "labels": [],
    }
    connection = connect(str(tmp_path / "payledger.db"))
    try:
        load_data(connection, data)
        stored = connection.execute(
            "SELECT txn_id, txn_type, ref_txn_id FROM transactions ORDER BY ts"
        ).fetchall()
        assert [(row["txn_id"], row["txn_type"], row["ref_txn_id"]) for row in stored] == [
            ("payment-1", "pay", None),
            ("refund-event-1", "reversal", "payment-1"),
        ]
    finally:
        connection.close()
