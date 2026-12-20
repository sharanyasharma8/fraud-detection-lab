# Rule versions

## Versions

| Version | Change |
|---|---|
| v1 | Original account, payment, reversal and referral rules |
| v2 | Adds the coordinated-network rule for linked transfers across accounts |

The other rule weights and policy thresholds are unchanged between these snapshots. The current rule version is v2.

## Compare versions

Run:

    python -m fraudlab.cli rules --seed 19

The command runs both versions against the same generated baseline dataset and the same dataset with the evolving-mule scenario enabled. It reports the full flagged metrics, scenario recall, review-capacity precision, customer friction and the number of times the coordinated-network rule fires.

The evolving-mule comparison checks whether the new graph rule detects transfer chains that rotate devices and payees. It is a controlled comparison on designed synthetic activity, not an independently observed attack.

## Reading the friction results

Customer friction is broken down by the simulated control assigned to each transaction. For each control, the report includes legitimate transactions, distinct legitimate users, legitimate transaction value and the decision counts for review, hold and block.

A transaction can receive more than one control, so counts across controls are not additive. These are simulated control assignments and not measurements of actual customer behaviour.


## Results

Seed 19 was used for both comparisons. Each version was evaluated on the same baseline data and on the same evolving-mule data.

| Dataset | Version | Flagged precision | Flagged recall | False-positive rate | Evolving-mule recall |
|---|---|---:|---:|---:|---:|
| Baseline | v1 | 84.62% | 80.06% | 0.74% | Not present |
| Baseline | v2 | 84.62% | 80.06% | 0.74% | Not present |
| Evolving mules | v1 | 84.62% | 78.57% | 0.74% | 0% |
| Evolving mules | v2 | 84.92% | 80.43% | 0.74% | 100% |

The baseline results are unchanged because the coordinated-network pattern is not present in that dataset. On the evolving-mule dataset, v1 fires the new rule zero times and misses all six labelled later-stage transfers. V2 fires it six times and flags all six. This is full flagged-set recall; the separate top-50 model comparison shows that none of those six transactions enter the 50-alert queue.

## Customer friction by control

The v2 baseline run on seed 19 reported 14 legitimate users with friction overall. The table shows the non-zero control breakdown. Values are synthetic transaction-value units, not a real currency.

| Control | Legitimate transactions | Legitimate users | Legitimate value | Review | Hold | Block |
|---|---:|---:|---:|---:|---:|---:|
| Hold rewards until settlement | 40 | 8 | 101,246.12 | 25 | 15 | 0 |
| Restrict sensitive activity | 1 | 1 | 5,275.27 | 1 | 0 | 0 |
| Review fund movement | 2 | 2 | 8,299.78 | 0 | 2 | 0 |
| Review rewards credited before reversal | 3 | 3 | 19,836.30 | 0 | 3 | 0 |
| Review unusual amount | 16 | 6 | 73,551.08 | 1 | 15 | 0 |

The remaining controls had no legitimate transactions assigned in this run. A transaction can receive more than one control, so transaction, user and value counts across rows are not additive. The values count legitimate transactions assigned to a control, including review decisions; they are not all held or blocked value.
