# Baseline results

## Held-out run

The baseline below was produced by the seeded synthetic generator with development seed 7 and held-out evaluation seed 19.

| Measure | Result |
|---|---:|
| Transactions | 6,543 |
| Injected fraud transactions | 316 |
| Flagged precision | 84.42% |
| Flagged recall | 73.73% |
| Flagged false-positive rate | 0.69% |
| Actioned precision | 82.11% |
| Actioned recall | 24.68% |
| Actioned false-positive rate | 0.27% |
| Precision among top 50 alerts | 100.00% |

## Recall by scenario

| Scenario | Recall |
|---|---:|
| Account takeover | 100.00% |
| Mule network | 100.00% |
| Referral farming | 100.00% |
| New-payee burst | 50.00% |
| Reversal abuse | 69.57% |

## Prevention impact

- Fraud value held or blocked: 251,520.00 synthetic value units.
- Legitimate value held or blocked: 76,575.59 synthetic value units.
- Legitimate users who received review, hold or block friction: 11.

## What the results show

The review queue identifies most injected activity while keeping the measured false-positive rate below 1% on this seed. The stricter hold/block policy has much lower recall, which is expected from the higher score thresholds.

New-payee bursts are detected only after the transfer count reaches the velocity threshold. Early transfers are not flagged yet. Reversal abuse is detected after enough prior reversals exist to raise the user's reversal ratio; earlier cycles remain harder to identify.

## Limitations

These figures describe one held-out run of a synthetic dataset whose scenarios and detection rules were designed together. They are not evidence of real-world fraud performance. Precision at the top 50 is especially sensitive to this dataset's scenario mix and should not be generalized.

Use a different held-out seed when publishing updated metrics. Do not tune thresholds against the seed used for the final reported result.
