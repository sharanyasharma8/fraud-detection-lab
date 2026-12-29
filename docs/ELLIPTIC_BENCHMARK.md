# External benchmark: Elliptic++ transaction graph

## Dataset and scope

The [official Elliptic++ repository](https://github.com/git-disl/EllipticPlusPlus) publishes three transaction-level CSV files:

- `txs_features.csv`: transaction IDs, time steps and feature columns.
- `txs_classes.csv`: transaction IDs and class labels.
- `txs_edgelist.csv`: directed transaction-to-transaction money-flow edges.

The published transaction dataset contains 203,769 transaction nodes, 234,355 money-flow edges and 49 time steps. Class 1 is illicit, class 2 is licit and class 3 is unknown. The original dataset paper is Youssef Elmougy and Ling Liu, *Demystifying Fraudulent Transactions and Illicit Nodes in the Bitcoin Network for Financial Forensics*, KDD 2023, [DOI: 10.1145/3580305.3599803](https://doi.org/10.1145/3580305.3599803).

The dataset is a public research benchmark for Bitcoin blockchain forensics. It is not a PayPal, card, UPI or bank-payment dataset. Results must be reported separately from the synthetic customer-account fraud lab and must not be described as PayPal-like production performance.

The dataset is not bundled with this repository. Download the three CSV files from the [official dataset page](https://github.com/git-disl/EllipticPlusPlus) and place them in `data/ellipticplusplus/`. The files are not copied into the repository.

## Temporal protocol

The benchmark follows the published classification tutorial's chronological partition:

- Training labels: time steps 1 through 34.
- Test labels: time steps 35 through 49.

Only labelled classes 1 and 2 contribute to supervised loss or final metrics. Class-3 transactions remain eligible as feature-bearing graph nodes, but their labels are never used.

The loader uses columns beginning with `Local_feature_` only. It deliberately excludes aggregate and augmented features because those can already encode neighborhood information and their exact temporal provenance is not guaranteed. Transaction IDs and time-step values are metadata, not model features.

The imputer and standard scaler are fitted using rows from the training history only. The fitted transformations are then applied to all graph nodes.

## Time-respecting graph construction

The edge list is converted into a directed historical message graph:

- Each retained edge connects a node at an earlier time step to a node at a strictly later time step.
- Edges whose endpoints share a time step are excluded.
- If the original edge points from the earlier transaction to the later transaction, it receives relation type 0.
- If the original edge points from the later transaction to the earlier transaction, the historical message is reversed and receives relation type 1. The relation type preserves the original edge orientation.
- Edges with a transaction ID absent from the feature table are skipped and counted.

This makes the message-passing graph time-respecting. A node can receive messages from earlier transactions, but later node features cannot send messages back into earlier node representations. Unknown-label nodes can contribute their local features when they are historical neighbors; class labels remain excluded from graph inputs.

## Models and metrics

The benchmark trains:

- GCN: two directed normalized-convolution layers with self-loops. In-degree normalization preserves the historical message direction without allowing later nodes to influence earlier representations.
- GraphSAGE: two directed mean-neighbor aggregation layers with separate root and neighbor transforms.
- R-GCN: two directed message-passing layers with separate weights for the two original edge orientations.
- Local-feature Logistic Regression: a non-graph baseline using the same local feature columns and chronological label split.

The graph models are trained only on labelled nodes from steps 1–34. The local Logistic Regression baseline is fitted on the same labelled training rows. The reported measures include average precision, ROC-AUC, precision@capacity, recall@capacity and false-positive rate@capacity.

## Run it

Install the graph-learning dependencies:

    python -m pip install -e ".[gnn]"

After downloading the three official CSV files into `data/ellipticplusplus/`, run:

    python -m fraudlab.cli elliptic --train-end-step 34 --capacity 200 --epochs 30

Paths can also be supplied explicitly:

    python -m fraudlab.cli elliptic --features data/ellipticplusplus/txs_features.csv --classes data/ellipticplusplus/txs_classes.csv --edges data/ellipticplusplus/txs_edgelist.csv

The JSON report includes loaded node and edge counts, time split, training and test class counts, skipped edges and model metrics. CI tests the loader and training path with a small synthetic CSV fixture; CI does not download or redistribute the external dataset.

## Limitations

- Bitcoin money-flow relationships differ from customer, device, payee and merchant relationships in payment products.
- The local features are anonymized and their individual meanings are not documented in the public CSV.
- Class 3 is unknown, not a confirmed legitimate class.
- The edge chronology is derived from the dataset's time-step fields. It is a conservative time-respecting evaluation, not a reconstruction of the full chain's real-time observation latency.
- The benchmark is transaction-node classification. It does not test wallet-address classification or the separate actor dataset.
- Metrics must be generated from the downloaded official files before any numerical result is quoted in the README or on a resume.
