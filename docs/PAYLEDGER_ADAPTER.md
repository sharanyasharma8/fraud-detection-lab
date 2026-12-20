# PayLedger event adapter

## Scope

The adapter converts finalized payment lifecycle events into the `transactions` rows used by the fraud lab. It is a boundary mapper, not a connection to a running payment service. The PayLedger source repository and its production event schema were not available when this adapter was implemented, so this document defines the explicit input contract that has been tested. Field names must be reconciled with the actual PayLedger payload before using production exports.

## Supported input

Each input row is a dictionary with an `event_type` or `type`, a user identifier, an amount and a timestamp.

| Input event type | Fraud-lab product | Fraud-lab transaction type |
|---|---|---|
| `payment`, `pay` | `payments` by default | `pay` |
| `capture` | `payments` by default | `pay` |
| `upi_transfer` | `upi` by default | `upi_transfer` |
| `bill_payment`, `bill_pay` | `card_bill` by default | `bill_pay` |
| `refund`, `reversal` | Original product when present, otherwise `payments` | `reversal` |

Product values may be supplied explicitly as `payments`, `upi`, `card_bill` or `rewards`. Payment and capture rows use `transaction_id`, `txn_id` or `id` as the stable transaction identifier. Use `id` only when the source defines it as the underlying transaction ID, not as a unique lifecycle-event ID. Refund and reversal rows use their own `event_id`, `refund_id`, `reversal_id`, `txn_id` or `id`, plus an explicit original payment reference in `original_txn_id`, `ref_txn_id`, `original_transaction_id` or `payment_id`.

Required common fields are:

- `user_id`: a non-negative integer.
- `amount`: a positive finite number in the same currency and unit used by the fraud-lab dataset.
- `ts`, `created_at` or `timestamp`: Unix seconds or an ISO 8601 timestamp.

Optional fields are `product`, `device_id`, `payee_key` or `beneficiary_id`, `counterparty_user_id` and `referral_id`. Missing device, payee, counterparty and referral values remain null. Naive ISO timestamps are interpreted as UTC. A supplied status must be successful, completed or settled; failed, pending and authorization-only events are rejected.

## Mapping behaviour

- A payment and its capture collapse into one transaction when they share a stable transaction identifier. The capture takes precedence because it represents the finalized amount and time.
- Exact duplicate rows are ignored. Conflicting duplicate payment, capture, refund or reversal records are rejected instead of silently overwriting data.
- Multiple different captures for one transaction are not aggregated. Partial or split captures must be consolidated upstream or represented by a source-specific adapter.
- Every refund or reversal remains a separate transaction row and must reference its original payment.
- A refund inherits the original transaction's product when that payment is in the same batch and the refund has no explicit product. Otherwise the default product is `payments`.
- Unknown event types raise by default. Use `strict=False` only for a mixed batch that intentionally contains unrelated events; filter or account for those events before running detection.
- Rows are returned in timestamp and transaction-ID order.

The fraud-lab schema does not store currency, payment status, source event ID separately, or partial-refund state. Convert amounts to one consistent currency and unit before mapping. Keep the source event IDs and raw payloads in the upstream ingestion system for audit and replay. The adapter does not deduplicate across separate batches.

## Example

```python
from fraudlab.adapters import map_payledger_rows

source_rows = [
    {
        "event_id": "evt-payment-1",
        "transaction_id": "txn-100",
        "event_type": "payment",
        "user_id": 5,
        "amount": 500,
        "currency": "INR",
        "created_at": "2025-01-01T10:00:00+05:30",
        "status": "succeeded",
    },
    {
        "event_id": "evt-capture-1",
        "transaction_id": "txn-100",
        "event_type": "capture",
        "user_id": 5,
        "amount": 500,
        "currency": "INR",
        "created_at": "2025-01-01T10:01:00+05:30",
        "status": "captured",
    },
    {
        "event_id": "evt-refund-1",
        "original_txn_id": "txn-100",
        "event_type": "refund",
        "user_id": 5,
        "amount": 125,
        "currency": "INR",
        "created_at": "2025-01-02T10:00:00+05:30",
        "status": "refunded",
    },
]

transactions = map_payledger_rows(source_rows)
```

The example maps to one payment row and one linked reversal row. The `currency` field is retained only in the source payload; callers must normalize and retain currency metadata outside this fraud-lab transaction schema.

## Validation boundary

The automated adapter tests cover event mapping, capture precedence, duplicate handling, invalid values, timestamp handling, original-payment references and insertion into the existing SQLite transaction schema. They validate the contract above. They do not establish compatibility with an unavailable PayLedger production schema or prove that every PayLedger lifecycle event is represented.
