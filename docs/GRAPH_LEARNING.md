# Temporal graph-learning experiment

## Objective

This experiment tests whether historical account relationships add useful signal to the existing point-in-time transaction features. It compares three graph encoders with the current v2 rule queue:

- GCN: a two-layer graph convolution that treats the typed edges as one adjacency structure.
- GraphSAGE: a two-layer neighborhood-aggregation model with separate root and mean-neighbor transforms.
- R-GCN: a two-layer relational graph convolution with a separate transformation for each relationship type.
- Rules v2: the existing explainable rule queue, unchanged.

The graph contains four node types: accounts, transactions, devices and payees. Typed edges represent account-initiated transactions, transaction-device links, transaction-payee links, successful account-device authentication, account-to-account transfers, referrals and payee additions. Node features are aggregate counts, amounts and activity summaries calculated from records available before the graph cutoff. Raw account, transaction, device and payee identifiers are used for indexing only.

The initial implementation uses core PyTorch tensor operations for all three graph architectures. This keeps message aggregation and normalization explicit and inspectable. It does not yet depend on PyTorch Geometric.

## Temporal evaluation protocol

The experiment divides one generated event stream into three strictly ordered windows:

1. Graph history: the earliest 40% of transactions, bounded by a timestamp cutoff. The graph is built only from auth, beneficiary, referral and transaction records with timestamps strictly earlier than this cutoff.
2. Supervised training: 50% of the transactions remaining after the graph cutoff. Only labels belonging to this window are used to train the risk-ranking head.
3. Test: the final chronological window. Its labels are read only after predictions have been generated, for metrics.

Timestamps are kept together at each boundary. The actual shares can differ from the requested shares because all rows at a boundary timestamp stay on the same side.

The graph is frozen at its cutoff for both supervised training and evaluation. For each later transaction, the model combines the historical embedding of its account with the existing point-in-time transaction feature vector. If an account was not represented in the historical snapshot, its graph embedding is zero and the model still receives the transaction features. No future account or relationship is inserted into the graph.

## Leakage controls

- The graph builder receives event tables only; labels are not an input.
- Only records with timestamps strictly less than the graph cutoff are included. Events at the cutoff and later events are excluded.
- Transaction IDs and account IDs are lookup keys, not input features.
- The existing feature builder computes each transaction's behavioural features from earlier observations.
- The supervised training labels are restricted to the middle time window.
- Test labels are restricted to the final time window and are used only by the capacity metrics.
- The graph remains unchanged while supervised training and test scoring run.

The graph is a historical snapshot, not a continuously updated streaming model. This conservative setup makes the timing boundary auditable; it does not measure the benefit of online graph refreshes.

## Model and metrics

All three graph models use a class-weighted binary cross-entropy objective. The experiment uses a fixed seed, 30 training epochs and a 24-dimensional hidden representation by default. The command-line options allow the epoch count, hidden width, split shares and review capacity to be changed for controlled experiments.

The GCN aggregates messages over the combined graph. GraphSAGE separately transforms the account's own representation and the mean of its neighbors. The R-GCN applies relation-specific weights before aggregation, allowing device-sharing, transfers, referrals and transaction links to contribute differently.

The output compares GCN, GraphSAGE, R-GCN, engineered-feature Logistic Regression, class-weighted Gradient Boosting and rules v2. All methods report precision@capacity, recall@capacity, false-positive rate@capacity and recall by labelled scenario. The graph models, Logistic Regression and rules also report average precision (the ranking-based PR summary) and ROC-AUC over the complete final test window. The rule thresholds are not tuned by this experiment.

Enable edge-type ablations to remove device, payee or account-transfer relationships one family at a time:

    python -m fraudlab.cli gnn --seed 19 --capacity 50 --epochs 30 --ablations

The ablations retain the same graph nodes, train/test transactions, model architecture and training settings. They remove the selected relation family and its reverse edges, and zero the matching graph-node aggregate channels (account device/authentication counts, payee counts, or inbound/outbound transfer counts). The separate point-in-time transaction feature vector is held constant across variants, so these are graph-message-passing ablations rather than removals of every device/payee/transfer signal from the complete model. They measure sensitivity to graph-side relationship information, not causal importance.

Run it with:

    python -m pip install -e ".[gnn]"
    python -m fraudlab.cli gnn --seed 19 --graph-share 0.4 --train-share 0.5 --capacity 50 --epochs 30

A smaller CI smoke run uses the minimum supported population and two epochs. For the full suite, install dev, ml and gnn extras.

## Multi-seed evaluation

A single generated seed is useful for debugging, but the model comparison should not be selected from one synthetic scenario. Run a fixed-capacity sweep over multiple generator seeds:

    python -m fraudlab.cli gnn-sweep --seeds 19 23 31 --capacity 50 --epochs 30

Each seed regenerates the synthetic event bundle and repeats the same graph-history, supervised-training and final-test split. The output retains every per-seed result and reports mean and population standard deviation for precision@capacity, recall@capacity, false-positive rate@capacity, average precision, ROC-AUC and scenario recall.

The sweep summarizes variability across the chosen generator seeds only. It does not provide confidence intervals for production behavior or independent validation against real fraud populations. Do not choose model architecture or thresholds by tuning repeatedly against the final reported seed set.

## Sequential investigation-budget optimization

The RL extension uses the R-GCN trained on the same graph-history and supervised-training windows. Its frozen account embedding and risk score are combined with standardized point-in-time transaction features. The Gymnasium observation additionally contains the remaining investigation budget, queue progress and the current account's prior hold, mitigation and successful-verification state. Evaluation labels and scenario names are not included in observations.

The action space contains:

- Allow: process the transaction without spending review capacity.
- Review: spend one slot on a simulated manual review. The simulator treats review as oracle adjudication: every labelled fraud transaction is confirmed and held, while a legitimate transaction is not held. This assumes perfect review precision and recall; it is not a measured review performance result.
- Step-up: spend one slot on a simulated additional verification. A seeded transaction hash models an 80% fraud-interception rate and a 98% legitimate-verification rate; both are simulation assumptions, not empirical claims.
- Hold: spend one slot to simulate temporarily holding the transaction.

An intervention after the budget is exhausted is treated as allow and receives a small invalid-action penalty. A successful fraud review or an explicit hold places the account in a simulated held state; successful fraud step-up challenges place it in a mitigated state. Later transactions from held or mitigated accounts are automatically held without consuming another review slot. When this automatic control overrides a requested agent action, Q-learning and DQN record the executed hold action for the learning update rather than crediting the ignored request. A successful legitimate step-up marks the account as verified. These state transitions let one decision change the consequences of later transactions from the same account. Rewards encode missed simulated loss, prevented simulated loss, customer friction and the intervention cost. The numerical reward weights, account-level controls and challenge success assumptions are design assumptions. They are not calibrated estimates of monetary loss or customer harm.

Tabular Q-learning discretizes the GNN risk score, network component size, pass-through ratio, amount ratio, transaction velocity, remaining budget, queue position and account intervention state. DQN uses the continuous R-GCN embedding, risk score, transaction features and the same budget/queue state. Both agents train only on the middle chronological window. The final window is rolled out greedily without parameter updates. Holdout labels are not included in observations and do not trigger policy updates. However, the simulator uses each transaction label after the selected action to model oracle review outcomes or seeded challenge outcomes and the resulting account hold, mitigation or verification state. Those observed outcomes can affect actions on later transactions from the same account. Labels are also used for retrospective reward and metrics. This is an oracle-style post-action feedback assumption, not a claim that the detector knows ground truth at runtime.

Tabular Q-learning uses a learning rate of 0.12 and discount factor of 0.95. Its exploration rate starts at 1.0, decays by 0.96 per episode and has a floor of 0.05. The update is:

\[
Q(s,a) \leftarrow Q(s,a) + \alpha
\left[r + \gamma \max_{a'} Q(s',a') - Q(s,a)\right]
\]

DQN uses a 128/64-unit ReLU multilayer perceptron with four Q-values, Adam at a learning rate of 0.001 and Smooth L1 (Huber) loss. Experience replay holds up to 20,000 transitions; batches of 32 are sampled every 16 environment steps, and the target network is synchronized every 100 optimizer updates. Its exploration rate starts at 1.0 and decays by 0.9 per episode to a 0.05 floor. These are reproducible baseline settings, not tuned hyperparameters.

The output compares tabular Q-learning and DQN with two non-RL baselines: selecting the top-K transactions by R-GCN score and the existing v2 rule queue, with K equal to the same review budget. Metrics for the learned policies count only explicit interventions that consume a review slot; subsequent automatic account controls are reported separately. The budget is applied to each held-out episode independently.

Run the sequential experiment with:

    python -m pip install -e ".[rl]"
    python -m fraudlab.cli rl --seed 19 --budget-fraction 0.05 --gnn-epochs 30 --q-episodes 30 --dqn-episodes 8

This is a finite-horizon resource-allocation problem: spending a review slot on the current case reduces the capacity available for later cases. It is therefore sequential, rather than a set of independent transaction classifications.

## Interpretation boundaries

The generator and abuse scenarios are synthetic and deliberately designed. A held-out chronological window from the same generator is not independent real-world validation. A good result would show performance on this simulation only; it would not establish that the model generalises to live payment systems, new fraud types or another company's customer network.

The graph cutoff is fixed for the entire supervised and test period. This is intentionally simple and auditable, but it does not capture new graph edges formed during those later windows. Account embeddings for accounts absent from the graph are zero, so cold-start performance depends on the point-in-time transaction features.

The graph and RL experiments do not connect to payment rails. RL actions are simulated, and reward weights plus the step-up success rate are assumptions rather than empirically calibrated quantities. Results are specific to the synthetic generator and must not be described as production risk reduction.

No performance figures are committed in this document. Metrics must be generated by the CLI and verified by CI before they are reported in the README or on a resume.
