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

The same setup was run on three generated datasets. The rules and model were not tuned against these results. The test fraud counts reflect the corrected ground truth, which no longer labels payment and reward cycles that were not reversed.

| Seed | Test transactions | Test fraud | Model precision@50 | Model recall@50 | Model false-positive rate | Rule precision@50 | Rule recall@50 | Rule false-positive rate |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 19 | 3,941 | 292 | 74.00% | 12.67% | 0.36% | 100.00% | 17.12% | 0.00% |
| 23 | 4,061 | 292 | 90.00% | 15.41% | 0.13% | 98.00% | 16.78% | 0.03% |
| 31 | 4,007 | 300 | 74.00% | 12.33% | 0.35% | 100.00% | 16.67% | 0.00% |

### What it found

At the same review capacity, the rule queue had higher precision and higher overall recall across all three seeds.

Reversal-abuse recall within the top 50 was mixed:

| Seed | Model reversal recall@50 | Rule reversal recall@50 |
|---:|---:|---:|
| 19 | 21.88% | 22.50% |
| 23 | 28.12% | 23.75% |
| 31 | 18.45% | 21.43% |

The model ranked more reversal-abuse transactions than the rules for seed 23, but fewer for seeds 19 and 31. Neither method ranked mule-network, referral-farming or new-payee-burst transactions in the top 50 on these runs. The model also ranked fewer account-takeover transactions than the rules across all three seeds.

## Evolving-mule scenario

The same chronological split was evaluated with the optional evolving-mule scenario enabled.

| Measure | Isolation Forest | Rules |
|---|---:|---:|
| Test transactions | 3,950 | 3,950 |
| Test fraud transactions | 298 | 298 |
| Precision@50 | 74.00% | 100.00% |
| Recall@50 | 12.42% | 16.78% |
| False-positive rate@50 | 0.36% | 0.00% |
| Evolving-mule recall@50 | 0.00% | 0.00% |

The rule engine detects all six labelled later-stage evolving-mule transactions when considering the full flagged set, but none rank within the top 50 for this test window. The Isolation Forest also fails to prioritize them. This is a review-capacity limitation, not a claim that the graph rule failed to fire.

## Larger dataset

With 1,500 baseline users, the later test window contained 11,376 transactions and 300 labelled fraud transactions.

| Measure | Isolation Forest | Rules |
|---|---:|---:|
| Precision@50 | 82.00% | 100.00% |
| Recall@50 | 13.67% | 16.67% |
| False-positive rate@50 | 0.08% | 0.00% |

The model remained below the rule queue at the same alert capacity.

## Interpretation

This experiment does not show that an Isolation Forest improves this detector. On these generated datasets, the explainable rules are the stronger primary detection approach at a fixed alert capacity. The model provides a benchmark and a way to surface unusual activity that may not yet match a known rule, but its alerts need investigation and should not independently trigger blocking.

## Limitations

- The data and fraud scenarios are synthetic and were designed alongside the detection logic.
- The chronological split is transaction-level, not user-level. A user can appear in both periods, reflecting a rolling detection setup but not measuring generalisation to entirely unseen users.
- The Isolation Forest ranks all later-window transactions; the rules rank only transactions that cross the rule-based review threshold. Both are truncated to the same top-50 review capacity.
- The optional evolving-mule scenario is intentionally constructed. Its failure to enter the top-50 queue shows the need to distinguish a detection rule firing from an alert being prioritized under a fixed review budget.
- Point-in-time features are computed using events earlier than each transaction. The scaler and model are fitted only on the training period.
- The three seeds share the same generator design and are not independent real-world validation.
- The top-50 results depend on the scenario mix and review capacity. They should not be generalized to a live fraud operation.
