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
| Account takeover | 100% |
| Mule network | 100% |
| Referral farming | 100% |
| New-payee burst | 50% |
| Reversal abuse | 80.43% |

## Stability across held-out seeds

The same rules were evaluated without changing thresholds on three different generated datasets.

| Evaluation seed | Transactions | Flagged precision | Flagged recall | False-positive rate | Actioned recall | Top 50 precision |
|---:|---:|---:|---:|---:|---:|---:|
| 19 | 6,543 | 84.62% | 80.06% | 0.74% | 42.41% | 100.00% |
| 23 | 6,743 | 84.04% | 81.65% | 0.76% | 42.41% | 98.00% |
| 31 | 6,654 | 84.85% | 79.75% | 0.71% | 42.41% | 100.00% |

Scenario recall remained stable across the three seeds: 100% for account takeover, mule activity and referral farming; 50% for new-payee bursts; and 79.89% to 83.15% for reversal abuse.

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

## Account network evaluation

The optional evolving-mule scenario adds three rings of accounts. Each ring uses separate devices and payees and forwards funds through a short account-to-account chain. Only the later-stage transfer attempts are labelled for evaluation. This scenario is evaluated separately so the base dataset remains unchanged.

| Measure | Evolving-mule run |
|---|---:|
| Transactions | 6,558 |
| Injected fraud transactions | 322 |
| Flagged precision | 84.92% |
| Flagged recall | 80.43% |
| Flagged false-positive rate | 0.74% |
| Actioned precision | 87.01% |
| Actioned recall | 41.61% |
| Actioned false-positive rate | 0.32% |
| Precision among top 50 alerts | 100.00% |
| Evolving-mule scenario recall | 100.00% |

The six labelled later-stage transactions were all detected by the network rule. The rule requires at least four linked accounts, three distinct account-to-account transfer pairs in the preceding 30 minutes, and a current pass-through ratio from 0.25 to below 0.7. It does not treat connectivity alone as sufficient evidence.

The network feature also excludes same-timestamp and future relationships. Repeated transfers between the same two accounts count as one relationship edge, not several links.

## What the results show

The base detector flags roughly four out of five injected fraud transactions across the tested seeds, while the measured false-positive rate remains below 0.8%. The optional account-network rule detects the designed evolving mule chains without increasing the base false-positive rate in these runs.

New-payee bursts are detected after the transfer count reaches the velocity threshold. Reversal abuse is detected after enough prior reversals or a reward-before-reversal sequence exists. The evolving-mule results show that a short transfer chain can be surfaced when single-account velocity and shared-device signals are deliberately weak.

## Limitations

These results describe designed synthetic scenarios and are not evidence of real-world fraud performance. The generator and rules were authored together, so the metrics show how the rules behave on the designed scenarios and the cost to legitimate simulated users. The three held-out seeds share the same scenario design; they are not independent real-world validation.

Precision at the top 50 is sensitive to this dataset's fraud mix and should not be generalized. The expanded run is a scale check on 18,935 transactions, not a production-scale benchmark. The evolving-mule scenario is deliberately constructed and should not be presented as an independently validated attack detector.

Use a separate held-out seed when evaluating rule changes. Do not tune thresholds against the seed used for the final reported result.
