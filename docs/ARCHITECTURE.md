# Architecture

## Data flow

    Synthetic event generator       PayLedger event adapter
              |                              |
              |                       Unified transaction rows
              |                              |
              +------------------------------+
                             |
                             v
                     SQLite event tables
          /         \
         v           v
    SQL investigations   Point-in-time features
         |                      |
         v                      v
    Case studies          Recent account graph
                                 |
                                 v
                           Explainable rules
                                 |
                                 v
                             Risk score
                                 |
                                 v
                            Policy engine
                       allow / review / hold / block
                                 |
                                 v
                              Evaluator
                                  ^
                                  |
                 Separate labels for training, simulation and evaluation

    Chronological feature window
              |
              v
        Isolation Forest
              |
              v
        Top alert queue
              |
              v
    Comparison with rule queue

    Temporal graph-learning experiment
              |
              v
    Label-free pre-cutoff graph snapshot
              |
              +------> GCN / GraphSAGE / R-GCN encoders
              |                 |
              |                 v
              |       Historical account embeddings
              |                 |
    Later point-in-time transaction features
              |                 |
              +-----------------+
                                |
                                v
                    Held-out risk ranking
                                |
                                v
                  Compare at fixed review capacity

    Frozen R-GCN account embeddings + risk scores
              |
              v
    Gymnasium investigation-budget environment
              |
       allow / review / step-up / hold
              |
       remaining budget changes per action
              |
       +------+------+
       |             |
       v             v
    Tabular Q       DQN
       |             |
       +------+------+
              |
              v
    Compare with R-GCN top-K and v2 rules

## Boundaries

- Labels are stored separately from event tables. SQL investigations and the rule engine do not read them; supervised models use labels only from their training windows, while the RL simulator also uses hidden labels to generate simulated rewards and post-action outcomes.
- SQL investigations and the rule engine do not read evaluation labels.
- Features use earlier events only. Events at the same timestamp and future events are excluded.
- The account graph uses relationships from the prior 30 minutes.
- Graph edges connect accounts through devices, payees, referrals and transfers.
- The coordinated-network rule requires at least four linked accounts, at least three distinct account-to-account transfer pairs and a current pass-through ratio from 0.25 to below 0.7.
- The PayLedger adapter validates finalized lifecycle events and maps them to the transaction schema. Its tested input contract is documented in docs/PAYLEDGER_ADAPTER.md; the production PayLedger schema has not been verified.
- A fixed seed reproduces the same users, events and labels.
- The policy engine simulates controls. It does not connect to payment rails.
- Each baseline mule ring has two devices shared by its four members. Each mule account also makes small, unlabelled payments from a personal device.
- The optional evolving-mule scenario uses unique devices and payees and a short chain of account-to-account transfers.
- The graph-learning experiment builds a separate heterogeneous snapshot of accounts, transactions, devices and payees using only records strictly earlier than its graph cutoff.
- The graph-model sweep repeats chronological graph/train/test evaluation across multiple generated seeds and reports per-seed metrics plus mean and standard deviation.
- The GCN ignores edge types, GraphSAGE combines root and mean-neighbor transforms, and the R-GCN uses relation-specific message transformations. The model comparison also includes engineered-feature Logistic Regression and class-weighted Gradient Boosting baselines. Both combine the historical account embedding with point-in-time transaction features. Optional graph ablations remove device, payee or transfer relation edges and matching graph-node aggregate channels while keeping point-in-time transaction features fixed.
- Graph-learning labels are not used to construct the graph. The supervised encoder and RL agents train only on the middle time window. In the held-out RL rollout, labels are excluded from observations and policy updates, but the simulator uses each label after an action to model review/challenge outcomes and resulting account state, as well as retrospective reward and metrics. This is an oracle-style feedback assumption.
- The graph snapshot remains frozen during supervised training and test scoring. This is not an online graph update.
- The RL simulator keeps labels and scenario names out of policy observations. Training labels support supervised GNN learning and simulated RL reward/outcome transitions. Holdout labels do not update policies, but are used after each action to simulate review/challenge outcomes and account-state changes, and for retrospective reward and metrics.
- Explicit review, step-up and hold interventions consume one unit of a finite episode budget. Spending capacity on one transaction changes the available actions for subsequent transactions. Automatic follow-up holds do not consume another slot.
- Manual review is simulated as oracle adjudication. Explicit holds apply regardless of the hidden label. Fraud step-up interception is assumed to succeed 80% of the time, and legitimate verification 98% of the time. These are simulation assumptions, not measured rates. Successful review/hold actions create a simulated account hold, and successful fraud step-up challenges create a mitigated-account state. Follow-up transactions are automatically controlled without consuming more review budget.
- Successful legitimate step-up verification creates a verified-account state. The account-state fields are included in subsequent observations.
- The RL metrics count only explicit review-budget interventions; automated follow-up controls are reported separately.
- Reward weights and the seeded step-up success rate are assumptions for simulation, not empirically calibrated customer-friction or financial-loss values.
- The GNN and RL policies are evaluation experiments only. The existing policy engine remains the only simulated decision path in the main fraud pipeline.

## Main tables

- users: account creation time.
- auth_events: login and credential events with device identifiers.
- beneficiaries: payee additions.
- transactions: product activity, value, device and relationship fields.
- referrals: referrer and referred-account links.
- labels: synthetic ground truth for evaluation and supervised experiments, kept separate from event tables.

## Scoring

Rules add weighted reason codes. The total is capped at 100. The policy maps scores to decisions:

| Score | Decision |
|---:|---|
| 0-29 | Allow |
| 30-59 | Review |
| 60-79 | Hold |
| 80-100 | Block |

A decision includes the reasons that contributed to the score and the simulated control text.

## Limitations

The generator and rules are designed together. Use different seeds for development and held-out evaluation, and describe results as a check of the designed scenarios rather than real-world fraud performance. The baseline mule investigation focuses on outgoing activity from mule accounts and does not attempt to identify victims. The evolving-mule scenario is deliberately constructed and is not independent real-world validation.

The graph-learning experiment uses an additional chronological split from one synthetic event stream. The graph is static after its initial cutoff, and accounts that have no representation in that snapshot use a zero graph embedding. Results need to be compared with rules at the same review capacity and should not be interpreted as production performance. The RL component is a simulator-only research experiment; its oracle post-action feedback, account controls and reward weights are assumptions, not calibrated real-world effects.
