# Fraud Detection Lab

A cross-product fraud investigation and prevention system built with Python, SQL and SQLite.

The project studies suspicious behaviour across payments, UPI transfers, card bill payments, account activity and rewards. It creates a reproducible synthetic dataset, investigates attack patterns with SQL, scores transactions with explainable rules and simulates prevention decisions.

## Project summary

- Built a synthetic event pipeline across payments, UPI transfers, card bill payments and rewards, linking activity through login, device, payee and referral relationships. Modelled five abuse patterns: account takeover, mule rings, reversal abuse, referral farming and new-payee bursts.
- Developed five core SQL investigations, point-in-time behavioural features and a label-isolated, reason-coded rules engine. It assigns allow, review, hold or block decisions with simulated step-up authentication, payee restrictions, transfer rate limits and reward holds.
- Evaluated on held-out seeds using precision, recall, false-positive rate, per-scenario detection and legitimate-customer impact.

## What it includes

- Seeded synthetic activity for 500 baseline users plus 39 injected mule and referral accounts across 30 days.
- Five baseline fraud patterns: account takeover, mule networks, reversal abuse, referral farming and new-payee bursts.
- An optional evolving mule-ring scenario where devices and payees rotate across accounts.
- A recent account graph linking shared devices, payees, referrals and account-to-account transfers. The coordinated-network rule requires at least four accounts, three distinct transfer links and a pass-through ratio from 0.25 to below 0.7 in the 30-minute window.
- Legitimate edge cases such as shared family devices, password resets, second devices, large purchases and normal bulk payments.
- Each baseline mule ring shares two devices across four accounts. Mule accounts also make small, unlabelled payments from personal devices.
- Point-in-time behavioural features and a 30-minute account relationship graph.
- Explainable risk scores with reason codes.
- Allow, review, hold and block decisions with simulated controls.
- Five core SQL investigations, plus an optional evolving-mule investigation and generated case studies.
- Evaluation on separate seeds, including precision, recall, false-positive rate, scenario recall and customer friction.
- Logistic Regression and Gradient Boosting comparisons trained on one generated seed and evaluated on a separate seed.
- An optional Isolation Forest baseline with a chronological train/test split and comparison against the rules.
- Versioned rule snapshots, including a comparison of the original rules with the coordinated-network rule on evolving mule activity.
- Customer-friction counts by simulated control, including affected legitimate transactions, users and transaction value.
- A temporal graph-learning experiment comparing GCN, GraphSAGE and relation-aware R-GCN risk ranking with the existing rule queue.
- A Gymnasium investigation-budget simulator comparing tabular Q-learning over discretized graph and behavioural signals with DQN over continuous R-GCN embeddings and point-in-time transaction features, both constrained by a finite review budget.

## Run it

Python 3.10 or newer is required.

Install the test dependency:

    python -m pip install -e ".[dev]"

Run the lab:

    python -m fraudlab.cli run --seed 7 --eval-seed 19

To generate a larger dataset:

    python -m fraudlab.cli run --seed 7 --eval-seed 19 --users 1500

To test the evolving mule-ring scenario:

    python -m fraudlab.cli run --seed 7 --eval-seed 19 --evolving-mules --db data/fraud-evolving.db --report docs/case_studies-evolving.md

The command creates a SQLite database at data/fraud.db, writes query-backed case studies to docs/case_studies.md and prints development and held-out evaluation metrics as JSON. Use separate --db and --report paths for optional runs so they do not replace the baseline artifacts. The optional evolving-mule run tests whether a 30-minute account graph detects linked transfer chains that use different devices and payees. The default is 500 baseline users; --users increases the synthetic population and must be at least 238.

Run the unsupervised anomaly baseline:

    python -m pip install -e ".[ml]"
    python -m fraudlab.cli anomaly --seed 19

The anomaly baseline chooses a timestamp cutoff near the first 40% of transactions and evaluates on later transactions. Events sharing the cutoff timestamp stay together in the test period, so the actual training fraction can be slightly lower. See [docs/ANOMALY.md](docs/ANOMALY.md) for the measured comparison and its limitations.

Run the supervised model comparison:

    python -m pip install -e ".[ml]"
    python -m fraudlab.cli models --train-seed 7 --test-seed 19

This compares Logistic Regression and Gradient Boosting with the v2 rule queue. The models use labels from the training seed only; the separate evaluation seed is held out. See [docs/MODEL_COMPARISON.md](docs/MODEL_COMPARISON.md).

Run the temporal graph-learning experiment:

    python -m pip install -e ".[gnn]"
    python -m fraudlab.cli gnn --seed 19 --graph-share 0.4 --train-share 0.5 --capacity 50 --epochs 30 --ablations

The experiment builds a label-free graph snapshot from the earliest time window, trains on a later labelled window and evaluates on the final chronological holdout. It compares GCN, GraphSAGE and a relation-aware R-GCN with engineered-feature Logistic Regression, class-weighted Gradient Boosting and the unchanged v2 rule queue at the same review capacity. Optional ablations remove device, payee or transfer relationship edges and their corresponding graph-node aggregate channels, while keeping point-in-time transaction features fixed. Full-test average precision and ROC-AUC complement the fixed-capacity metrics. The graph remains frozen at its cutoff, target events are represented by point-in-time features, and test labels are used only for evaluation. See [docs/GRAPH_LEARNING.md](docs/GRAPH_LEARNING.md) for the data protocol and limitations.

Run the multi-seed graph-model comparison:

    python -m fraudlab.cli gnn-sweep --seeds 19 23 31 --capacity 50 --epochs 30

This reruns the same chronological protocol independently on each synthetic seed and reports per-seed results plus mean and standard deviation. It reduces reliance on a single generated scenario but does not establish real-world performance.

Run sequential investigation-budget optimization:

    python -m pip install -e ".[rl]"
    python -m fraudlab.cli rl --seed 19 --budget-fraction 0.05 --gnn-epochs 30 --q-episodes 30 --dqn-episodes 8

The RL experiment first trains an R-GCN on the middle chronological window. The DQN receives frozen account embeddings, graph risk scores and standardized point-in-time transaction features. Tabular Q-learning instead uses discretized graph risk, network component size, pass-through ratio, amount ratio and transaction velocity. Both policies also account for remaining review budget, queue position and prior account-control state. The Gymnasium environment simulates allow, manual review, step-up verification and hold actions. Each explicit intervention consumes one review slot. Manual review is modeled as oracle adjudication, while fraud step-up succeeds at an assumed 80% rate and legitimate verification at 98%. Successful review/hold actions can place an account into a simulated held state, while successful fraud step-up challenges mitigate that account's later activity. Subsequent account controls do not consume additional review slots. These outcome assumptions are exposed in the experiment report and are not calibrated real-world rates. Tabular Q-learning and DQN are compared on the final holdout against GNN top-K review and the existing rules at the same budget. Training labels drive GNN and policy learning. During the greedy holdout rollout, labels stay out of observations and no policy updates occur, but the simulator uses each label after an action to model review or challenge outcomes and resulting account state. This is an oracle-style post-action feedback assumption, not a production capability. See [docs/GRAPH_LEARNING.md](docs/GRAPH_LEARNING.md) for reward assumptions and limitations.

Run the external Elliptic++ temporal graph benchmark:

    python -m pip install -e ".[gnn]"
    python -m fraudlab.cli elliptic --train-end-step 34 --capacity 200 --epochs 30

Download the official `txs_features.csv`, `txs_classes.csv` and `txs_edgelist.csv` files from the [Elliptic++ repository](https://github.com/git-disl/EllipticPlusPlus) and place them in `data/ellipticplusplus/`. The benchmark uses local transaction features only, fits preprocessing on the training history and passes graph messages strictly from earlier time steps to later ones. It compares GCN, GraphSAGE and R-GCN with local-feature Logistic Regression using the time-step 1–34 / 35–49 split. Elliptic++ is a Bitcoin blockchain dataset, not a customer-payment dataset; interpret its results separately. See [docs/ELLIPTIC_BENCHMARK.md](docs/ELLIPTIC_BENCHMARK.md).

Compare the rule versions:

    python -m fraudlab.cli rules --seed 19

This evaluates v1 and v2 on the same baseline and evolving-mule datasets. See [docs/RULE_VERSIONS.md](docs/RULE_VERSIONS.md).

Run the full test suite, including graph-learning tests:

    python -m pip install -e ".[dev,ml,gnn,rl]"
    pytest

Use a development seed to inspect rules and a different held-out seed for reported metrics. The CLI evaluates the seed passed through --eval-seed; it does not automatically tune thresholds.

## Architecture

    Synthetic events
          |
          v
    SQLite event tables ------> SQL investigations ------> Case studies
          |
          +-------------------> Point-in-time features
                                      |
                                      v
                                  Rule engine
                                      |
                                  Risk score
                                  + reasons
                                      |
                                      v
                                  Policy engine
                              allow / review / hold / block
                                      |
                                      v
                                    Evaluator <------ Evaluation-only labels

Labels are stored separately from the event tables. Neither the SQL investigations nor the rule engine reads them.

See docs/ARCHITECTURE.md for the data flow and design decisions.

## Data model

| Table | Purpose |
|---|---|
| users | Account creation |
| auth_events | Successful and failed logins, credential changes and device history |
| beneficiaries | Payee additions |
| transactions | Payment, transfer, bill, reward and reversal events across products |
| referrals | Referrer and referred-account relationships |
| labels | Synthetic ground truth used only for evaluation |

All timestamps are Unix seconds. A transaction represents an outgoing activity by user_id; counterparty_user_id identifies an internal recipient when one exists.

## Investigations

1. Account takeover: a new device, credential change and outgoing activity.
2. Mule network: accounts forwarding incoming funds and sharing devices.
3. Reversal abuse: repeated reversals and rewards linked to those payments.
4. Referral farming: referral clusters with shared devices.
5. New-payee burst: repeated transfers to a recently added payee.
6. Evolving mule ring: multi-account transfer chains with rotating devices and payees.

Every query includes a hypothesis, a legitimate alternative explanation and an explicit rule. Query results are used to generate docs/case_studies.md for the baseline run and docs/case_studies-evolving.md for the optional evolving-mule run.

## Evaluation

The evaluator reports results at two decision levels:

- Flagged: review, hold or block.
- Actioned: hold or block.

It also reports precision among the top 50 alerts, recall by scenario, value held or blocked, and the number of legitimate users who receive friction. Customer friction is broken down by control, with legitimate transaction, user and value counts. A transaction may receive more than one control, so per-control counts are not additive. The measured seed-19 baseline is recorded in [docs/RESULTS.md](docs/RESULTS.md).

## Important limitations

This lab uses synthetic activity and deliberately injected scenarios. The generator and detection rules are authored together, so results show how these rules behave on the designed scenarios and what they cost legitimate users. They are not evidence of real-world fraud performance.

Use a development seed to inspect rules and a different held-out seed for reported metrics. Do not use evaluation labels as model features or detection conditions.

The initial mule investigation detects activity from the receiving mule accounts. The optional evolving-mule scenario tests account-network detection across a short transfer chain. Victim-side detection is out of scope. Product and event schemas are illustrative; no live payment system is connected.

## PayLedger adapter

fraudlab/adapters.py maps finalized payment, capture, UPI transfer, bill payment, refund and reversal events into the shared transaction schema. It validates identifiers, amounts, timestamps and event status, gives captures precedence over matching payment events, and rejects conflicting duplicates or refunds without an original payment reference. See [docs/PAYLEDGER_ADAPTER.md](docs/PAYLEDGER_ADAPTER.md) for the input contract, mapping behaviour and integration example. The contract is covered by adapter tests and SQLite insertion tests. The actual PayLedger production schema was not available for verification, so source field names and lifecycle semantics still need to be checked before connecting a real export. Currency conversion, split captures and cross-batch deduplication remain upstream responsibilities.

## Project structure

    fraudlab/
      __init__.py
      adapters.py
      cli.py
      db.py
      evaluate.py
      features.py
      network.py
      anomaly.py
      graph_learning.py
      graph_sweep.py
      rl_optimization.py
      elliptic_benchmark.py
      model_comparison.py
      rule_comparison.py
      generator.py
      policy.py
      report.py
      rules.py
    sql/
    tests/
    docs/
