# Model comparison

This experiment compares two supervised models with the current rule queue:

- Logistic Regression with balanced class weights and a StandardScaler fitted on the training seed.
- Gradient Boosting with balanced sample weights.
- The v2 rule queue as a fixed baseline.

Install the model dependency and run it with:

    python -m pip install -e ".[ml]"
    python -m fraudlab.cli models --train-seed 7 --test-seed 19

The models are fitted on the labelled events from the training seed and scored on a separately generated evaluation seed. The evaluation labels are used only after scoring. Transaction IDs, user IDs and scenario labels are not model features. The feature builder computes behavioural values from events available before each transaction.

Each method is evaluated at the same review capacity. The two classifiers rank all test transactions; the rule queue ranks only transactions that cross its review threshold. The output includes precision, recall, false-positive rate and recall by scenario within the review capacity.

## Results

Training used seed 7. Seeds 19 and 23 were held out for evaluation. Each run used a review capacity of 50.

| Evaluation seed | Method | Precision@50 | Recall@50 | False-positive rate@50 |
|---:|---|---:|---:|---:|
| 19 | Logistic Regression | 98.00% | 15.51% | 0.02% |
| 19 | Gradient Boosting | 94.00% | 14.87% | 0.05% |
| 19 | Rules v2 | 100.00% | 15.82% | 0.00% |
| 23 | Logistic Regression | 92.00% | 14.56% | 0.06% |
| 23 | Gradient Boosting | 90.00% | 14.24% | 0.08% |
| 23 | Rules v2 | 98.00% | 15.51% | 0.02% |

The rules ranked first on precision and recall in both held-out runs. Logistic Regression came closest. Gradient Boosting ranked fewer fraud transactions in the top 50.

At seed 19, Logistic Regression's top 50 included account-takeover, referral-farming and reversal-abuse activity, but no mule-network or new-payee-burst activity. Gradient Boosting mainly ranked reversal-abuse activity. The same pattern held at seed 23.

On the evolving-mule dataset, none of the three methods placed a labelled evolving-mule transaction in the top 50. The rule-version comparison in [docs/RULE_VERSIONS.md](docs/RULE_VERSIONS.md) shows that v2 still flags all six later-stage transfers when the full flagged set is considered. Detection and review-queue prioritisation are separate measures.

## Interpretation

The supervised models are useful benchmarks, but these runs do not support replacing the explainable rules with either model. Their results should not be used to claim production performance.

The generated data and labels are synthetic and share the same scenario design across seeds. This is a held-out-seed comparison, not evidence of performance on real payment data or unseen fraud types. The models do not change the rule-based decision policy.
