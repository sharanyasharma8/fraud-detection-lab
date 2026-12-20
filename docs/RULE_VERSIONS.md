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
