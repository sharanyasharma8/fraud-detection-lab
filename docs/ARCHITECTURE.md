# Architecture

## Data flow

    Synthetic event generator
              |
              v
       SQLite event tables
          /         \
         v           v
    SQL queries   Point-in-time features
         |           |
         v           v
    Case studies   Explainable rules
                       |
                       v
                   Risk score
                       |
                       v
                  Policy engine
             allow / review / hold / block
                       |
                       v
                    Evaluator
                       ^
                       |
                Evaluation labels

## Boundaries

- Labels are kept in a separate table and are only read by the evaluator.
- SQL investigations and the rule engine do not read evaluation labels.
- Features are computed in transaction-time order using earlier events only.
- A fixed seed reproduces the same users, events and labels.
- The policy engine simulates controls. It does not connect to payment rails.

## Main tables

- users: account creation time.
- auth_events: login and credential events with device identifiers.
- beneficiaries: when a payee was added.
- transactions: product activity, value, device and relationship fields.
- referrals: referrer and referred-account links.
- labels: scenario ground truth for evaluation only.

## Scoring

Rules add weighted reason codes. The total is capped at 100. The policy maps scores to decisions:

| Score | Decision |
|---:|---|
| 0-29 | Allow |
| 30-59 | Review |
| 60-79 | Hold |
| 80-100 | Block |

A decision includes the reasons that contributed to the score and the simulated control text.

## Limitations

The generator and rules are designed together. Use different seeds for development and held-out evaluation, and describe results as a check of the designed scenarios rather than real-world fraud performance. The current mule investigation focuses on outgoing activity from mule accounts and does not attempt to identify victims.
