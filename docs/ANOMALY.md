# Anomaly baseline

## Method

The optional anomaly experiment compares an Isolation Forest with the existing rule queue.

- Transactions are sorted by timestamp and split chronologically.
- A timestamp cutoff is selected near the requested 40% training share. All transactions at the cutoff timestamp stay together in the test period, so the actual training fraction can be slightly lower than requested.
- The earlier period is used to fit a StandardScaler and Isolation Forest; the later period is used for scoring and evaluation.
- The model uses behavioural, transaction, device, payee, referral, reversal and account-network features.
- Transaction IDs, user IDs and fraud labels are not model inputs.
- Evaluation labels are read only after scores are produced.
- Both methods are capped at the same review capacity of 50 alerts by default. The rule queue can contain fewer alerts if fewer transactions cross its policy thresholds.

The model uses 150 trees, a 2% contamination setting and a fixed random seed. The contamination value is a model setting, not a claimed fraud prevalence.

Run it with:

    python -m pip install -e ".[ml]"
    python -m fraudlab.cli anomaly --seed 19

The command prints the requested and actual training fractions, cutoff timestamp, training and test counts, and top-50 metrics for the model and rules. Input checks reject duplicate transaction or label IDs, unknown label references, non-finite model features and event bundles that contain evaluation labels.

## Results

The same setup was run on three generated datasets. The rules and model were not tuned against these results.

| Seed | Model precision@50 | Model recall@50 | Model false-positive rate | Rule precision@50 | Rule recall@50 | Rule false-positive rate |
|---:|---:|---:|---:|---:|---:|---:|
| 19 | 92.00% | 14.56% | 0.11% | 100.00% | 15.82% | 0.00% |
| 23 | 92.00% | 14.94% | 0.11% | 98.00% | 15.91% | 0.03% |
| 31 | 86.00% | 13.61% | 0.19% | 100.00% | 15.82% | 0.00% |

### What it found

At the same review capacity, the rule queue ranked higher precision and slightly higher overall recall across all three seeds.

The Isolation Forest found a greater share of reversal-abuse transactions within the top 50:

| Seed | Model reversal recall@50 | Rule reversal recall@50 |
|---:|---:|---:|
| 19 | 23.91% | 19.57% |
| 23 | 25.57% | 21.59% |
| 31 | 21.74% | 19.57% |

The model did not rank mule-network, referral-farming or new-payee-burst transactions in the top 50 on these runs. It also ranked fewer account-takeover transactions than the rules.

## Evolving-mule scenario

The same chronological split was evaluated with the optional evolving-mule scenario enabled.

| Measure | Isolation Forest | Rules |
|---|---:|---:|
| Precision@50 | 90.00% | 100.00% |
| Recall@50 | 14.33% | 15.92% |
| False-positive rate@50 | 0.14% | 0.00% |
| Evolving-mule recall@50 | 0.00% | 0.00% |

The rule engine detects all six labelled later-stage evolving-mule transactions when considering the full flagged set, but none rank within the top 50 for this test window. The Isolation Forest also fails to prioritize them. This is a review-capacity limitation, not a claim that the graph rule failed to fire.

## Larger dataset

With 1,500 baseline users, the later test window contained 11,361 transactions and 316 labelled fraud transactions.

| Measure | Isolation Forest | Rules |
|---|---:|---:|
| Precision@50 | 84.00% | 100.00% |
| Recall@50 | 13.29% | 15.82% |
| False-positive rate@50 | 0.07% | 0.00% |

The model remained below the rule queue at the same alert capacity.

## Interpretation

This experiment does not show that an Isolation Forest improves this detector. On this dataset, the explainable rules are the stronger primary detection approach. The model is useful as a benchmark and as a way to surface unusual activity that may not yet match a known rule, but its alerts need investigation and should not independently trigger blocking.

## Limitations

- The data and fraud scenarios are synthetic and were designed alongside the detection logic.
- The chronological split is transaction-level, not user-level. A user can appear in both periods, reflecting a rolling detection setup but not measuring generalisation to entirely unseen users.
- The Isolation Forest ranks all later-window transactions; the rules rank only transactions that cross the rule-based review threshold. Both are truncated to the same top-50 review capacity.
- The optional evolving-mule scenario is intentionally constructed. Its failure to enter the top-50 queue shows the need to distinguish a detection rule firing from an alert being prioritized under a fixed review budget.
- Point-in-time features are computed using events earlier than each transaction. The scaler and model are fitted only on the training period.
- The three seeds share the same generator design and are not independent real-world validation.
- The top-50 results depend on the scenario mix and review capacity. They should not be generalized to a live fraud operation.
