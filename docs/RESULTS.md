# Baseline results

## Held-out evaluation: seed 19

Development seed 7 and held-out seed 19 were run separately.

| Measure | Result |
|---|---:|
| Transactions | 6,543 |
| Injected fraud transactions | 316 |
| Flagged precision | 84.62% |
| Flagged recall | 80.06% |
| Flagged false-positive rate | 0.74% |
| Actioned precision | 87.01% |
| Actioned recall | 42.41% |
| Actioned false-positive rate | 0.32% |
| Precision among top 50 alerts | 100.00% |

### Recall by scenario

| Scenario | Recall |
|---|---:|
| Account takeover | 100.00% |
| Mule network | 100.00% |
| Referral farming | 100.00% |
| New-payee burst | 50.00% |
| Reversal abuse | 80.43% |

### Prevention impact

- Fraud value held or blocked: 294,360.00 synthetic value units.
- Legitimate value held or blocked: 96,411.89 synthetic value units.
- Legitimate users who received review, hold or block friction: 14.

## Stability across held-out seeds

The same rules were evaluated without changing thresholds on three different generated datasets.

| Evaluation seed | Transactions | Flagged precision | Flagged recall | False-positive rate | Actioned recall | Top 50 precision |
|---:|---:|---:|---:|---:|---:|---:|
| 19 | 6,543 | 84.62% | 80.06% | 0.74% | 42.41% | 100.00% |
| 23 | 6,743 | 84.04% | 81.65% | 0.76% | 42.41% | 98.00% |
| 31 | 6,654 | 84.85% | 79.75% | 0.71% | 42.41% | 100.00% |

Scenario recall was consistent across these seeds:

- Account takeover: 100%.
- Mule network: 100%.
- Referral farming: 100%.
- New-payee burst: 50%.
- Reversal abuse: 79.89% to 83.15%.

## Expanded dataset run

A separate run used 1,500 baseline users plus the injected mule and referral accounts.

| Measure | Result |
|---|---:|
| Transactions | 18,935 |
| Injected fraud transactions | 316 |
| Flagged precision | 80.58% |
| Flagged recall | 78.80% |
| Flagged false-positive rate | 0.32% |
| Actioned precision | 83.75% |
| Actioned recall | 42.41% |
| Actioned false-positive rate | 0.14% |
| Precision among top 50 alerts | 100.00% |

The expanded run retained 100% recall for account takeover, mule network and referral farming, 50% for new-payee bursts and 78.26% for reversal abuse.

## What the results show

The score-based review queue flags roughly four out of five injected fraud transactions across the tested seeds, while the measured false-positive rate remains below 0.8%. The hold/block policy is more selective and captures fewer transactions.

The new rewarded-reversal signal improves detection once a reward has been credited and the associated payment is reversed. It does not predict a future reversal before it happens. New-payee bursts are detected after the transfer count reaches the velocity threshold; early transfers remain below the threshold.

## Limitations

These results describe designed synthetic scenarios and are not evidence of real-world fraud performance. The generator and rules were written together, so the metrics measure behaviour on these scenarios and the cost to legitimate simulated users. The three held-out seeds share the same scenario design; they are not independent real-world validation.

Precision at the top 50 is sensitive to this dataset's fraud mix and should not be generalized. The expanded run is a scale check on 18,935 transactions, not a production-scale benchmark.

Use a separate held-out seed when evaluating rule changes. Do not tune thresholds against the seed used for the final reported result.
