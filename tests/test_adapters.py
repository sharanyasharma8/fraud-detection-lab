from fraudlab.adapters import map_payledger_rows


def test_maps_payment_and_refund_rows():
    rows = map_payledger_rows([
        {
            "id": "p1", "created_at": "2025-01-01T00:00:00+00:00",
            "user_id": 5, "type": "payment", "amount": 500,
            "beneficiary_id": "payee_1",
        },
        {
            "id": "r1", "created_at": "2025-01-01T01:00:00+00:00",
            "user_id": 5, "type": "refund", "amount": 500,
            "original_txn_id": "p1",
        },
    ])
    assert len(rows) == 2
    assert rows[0]["txn_type"] == "pay"
    assert rows[1]["txn_type"] == "reversal"
    assert rows[1]["ref_txn_id"] == "p1"
