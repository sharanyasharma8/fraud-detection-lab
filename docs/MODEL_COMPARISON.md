# Model comparison

This experiment compares two supervised models with the current rule queue:

- Logistic Regression with balanced class weights and a StandardScaler fitted on the training seed.
- Gradient Boosting with balanced sample weights.
- The v2 rule queue as a fixed baseline.

Run it with:

    python -m fraudlab.cli models --train-seed 7 --test-seed 19

The models are fitted on the labelled events from the training seed and scored on a separately generated evaluation seed. The evaluation labels are used only after scoring. Transaction IDs, user IDs and scenario labels are not model features. The feature builder computes behavioural values from events available before each transaction.

Each method is evaluated at the same review capacity. The two classifiers rank all test transactions; the rule queue ranks only transactions that cross its review threshold. The output includes precision, recall, false-positive rate and recall by scenario within the review capacity.

The generated data and labels are synthetic and share the same scenario design across seeds. This is a held-out-seed comparison, not evidence of performance on real payment data or unseen fraud types. The models are benchmarks and do not change the rule-based decision policy.
