# Baseline results

## Held-out evaluation: seed 19

Development seed 7 and held-out seed 19 were run separately. The corrected generator labels only payment and reward cycles that actually receive a reversal.

| Measure | Result |
|---|---:|
| Transactions | 6,567 |
| Injected fraud transactions | 300 |
| Flagged precision | 79.26% |
| Flagged recall | 79.00% |
| Flagged false-positive rate | 0.99% |
| Actioned precision | 87.01% |
| Actioned recall | 44.67% |
| Actioned false-positive rate | 0.32% |
| Precision among top 50 alerts | 100.00% |

### Recall by scenario

| Scenario | Recall |
|---|---:|
| Account takeover | 100% |
| Mule network | 100% |
| Referral farming | 100% |
| New-payee burst | 50% |
| Reversal abuse | 78.57% |

## Stability across held-out seeds

The same rules were evaluated without changing thresholds on three different generated datasets.

| Evaluation seed | Transactions | Flagged precision | Flagged recall | False-positive rate | Actioned precision | Actioned recall | Actioned false-positive rate | Top 50 precision |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 19 | 6,567 | 79.26% | 79.00% | 0.99% | 87.01% | 44.67% | 0.32% | 100.00% |
| 23 | 6,767 | 78.83% | 80.67% | 1.01% | 84.28% | 44.67% | 0.39% | 98.00% |
| 31 | 6,678 | 79.46% | 78.67% | 0.96% | 88.74% | 44.67% | 0.27% | 100.00% |

Scenario recall remained stable across the three seeds: 100% for account takeover, mule activity and referral farming; 50% for new-payee bursts; and 77.98% to 81.55% for reversal abuse.

## Expanded dataset run

A separate run used 1,500 baseline users plus the injected mule and referral accounts.

| Measure | Result |
|---|---:|
| Transactions | 18,959 |
| Injected fraud transactions | 300 |
| Flagged precision | 75.40% |
| Flagged recall | 77.67% |
| Flagged false-positive rate | 0.41% |
| Actioned precision | 83.75% |
| Actioned recall | 44.67% |
| Actioned false-positive rate | 0.14% |
| Precision among top 50 alerts | 100.00% |

## Account network evaluation

The optional evolving-mule scenario adds three rings of accounts. Each ring uses separate devices and payees and forwards funds through a short account-to-account chain. Only the later-stage transfer attempts are labelled for evaluation. This scenario is evaluated separately so the base dataset remains unchanged.

| Measure | Evolving-mule run |
|---|---:|
| Transactions | 6,582 |
| Injected fraud transactions | 306 |
| Flagged precision | 79.67% |
| Flagged recall | 79.41% |
| Flagged false-positive rate | 0.99% |
| Actioned precision | 87.01% |
| Actioned recall | 43.79% |
| Actioned false-positive rate | 0.32% |
| Precision among top 50 alerts | 100.00% |
| Evolving-mule scenario recall | 100.00% |

The six labelled later-stage transactions were all detected by the network rule in the full flagged set. The rule requires at least four linked accounts, three distinct account-to-account transfer pairs in the preceding 30 minutes, and a current pass-through ratio from 0.25 to below 0.7. It does not treat connectivity alone as sufficient evidence.

The network feature also excludes same-timestamp and future relationships. Repeated transfers between the same two accounts count as one relationship edge, not several links.

## What the results show

The base detector flags roughly four out of five injected fraud transactions across the tested seeds, while the measured false-positive rate is close to 1%. The optional account-network rule detects all designed evolving-mule labels in the full flagged set. Top-50 alert precision remains high, but the measured recall and false-positive rates changed after the ground truth was corrected.

The expanded dataset is a scale check, not a production-scale benchmark. It shows a lower flagged precision than the 500-user run, which is expected to be sensitive to the changed mix of legitimate activity and injected scenarios.

## Limitations

These results describe designed synthetic scenarios and are not evidence of real-world fraud performance. The generator and rules were authored together, so the metrics show how the rules behave on the designed scenarios and the cost to legitimate simulated users. The three held-out seeds share the same scenario design; they are not independent real-world validation.

Precision at the top 50 is sensitive to this dataset's fraud mix and should not be generalized. The expanded run is a scale check on 18,959 transactions, not a production-scale benchmark. The evolving-mule scenario is deliberately constructed and should not be presented as an independently validated attack detector.

Use a separate held-out seed when evaluating rule changes. Do not tune thresholds against the seed used for the final reported result.
