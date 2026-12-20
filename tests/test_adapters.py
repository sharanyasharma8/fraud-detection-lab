from fraudlab.adapters import _timestamp, map_payledger_rows


def test_maps_payment_capture_and_refund_once():
    rows = map_payledger_rows([
        {
            "id": "payment_event",
            "transaction_id": "p1",
            "created_at": "2025-01-01T00:00:00+00:00",
            "user_id": 5,
            "type": "payment",
            "amount": 500,
        },
        {
            "id": "capture_event",
            "transaction_id": "p1",
            "created_at": "2025-01-01T00:01:00+00:00",
            "user_id": 5,
            "type": "capture",
            "amount": 500,
        },
        {
            "id": "refund_event",
            "original_txn_id": "p1",
            "created_at": "2025-01-01T01:00:00+00:00",
            "user_id": 5,
            "type": "refund",
            "amount": 500,
        },
    ])

    assert len(rows) == 2
    payment = next(row for row in rows if row["txn_type"] == "pay")
    refund = next(row for row in rows if row["txn_type"] == "reversal")
    assert payment["txn_id"] == "p1"
    assert refund["txn_id"] == "refund_event"
    assert refund["ref_txn_id"] == "p1"


def test_naive_timestamps_are_treated_as_utc():
    assert _timestamp("2025-01-01T00:00:00") == _timestamp(
        "2025-01-01T00:00:00+00:00"
    )



def test_refund_without_original_payment_is_rejected():
    import pytest

    with pytest.raises(ValueError, match="original payment ID"):
        map_payledger_rows([{
            "id": "refund_event",
            "created_at": "2025-01-01T01:00:00+00:00",
            "user_id": 5,
            "type": "refund",
            "amount": 500,
        }])
