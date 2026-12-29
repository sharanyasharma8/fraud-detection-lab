"""Leakage-aware Elliptic++ transaction graph benchmark.

The benchmark consumes the three CSV files published by the Elliptic++
Transactions Dataset. It uses local transaction features only and creates
strictly time-directed messages from earlier to later time steps.
"""

import csv
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class EllipticGraphData:
    transaction_ids: np.ndarray
    time_steps: np.ndarray
    labels: np.ndarray
    local_features: np.ndarray
    edge_index: np.ndarray
    edge_type: np.ndarray
    local_feature_columns: tuple
    skipped_missing_node_edges: int
    skipped_same_time_edges: int


def _required_columns(fieldnames, required, filename):
    available = set(fieldnames or ())
    missing = sorted(set(required).difference(available))
    if missing:
        raise ValueError(
            f"{filename} is missing required columns: {', '.join(missing)}"
        )


def _local_feature_columns(fieldnames):
    columns = [
        name for name in (fieldnames or ())
        if name.startswith("Local_feature_")
    ]
    if not columns:
        raise ValueError("Feature CSV must include Local_feature_* columns")

    def suffix(name):
        try:
            return int(name.rsplit("_", 1)[1])
        except (IndexError, ValueError) as exc:
            raise ValueError(f"Invalid local feature column name: {name}") from exc

    columns.sort(key=suffix)
    return columns


def _read_classes(path):
    labels = {}
    with Path(path).open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        _required_columns(reader.fieldnames, ("txId", "class"), Path(path).name)
        for row in reader:
            try:
                transaction_id = int(row["txId"])
                label = int(row["class"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Class CSV contains a non-integer transaction ID or class") from exc
            if transaction_id in labels:
                raise ValueError(f"Duplicate class row for transaction {transaction_id}")
            if label not in {1, 2, 3}:
                raise ValueError(f"Unsupported Elliptic++ class value: {label}")
            labels[transaction_id] = label
    return labels


def load_elliptic_dataset(features_path, classes_path, edges_path):
    """Read txs_features.csv, txs_classes.csv and txs_edgelist.csv.

    Only Local_feature_* values become model inputs. Aggregate and augmented
    columns are intentionally excluded because they may already encode
    neighborhood information and their temporal provenance is not guaranteed.
    """
    features_path = Path(features_path)
    classes_path = Path(classes_path)
    edges_path = Path(edges_path)

    with features_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        _required_columns(
            reader.fieldnames, ("txId", "Time step"), features_path.name
        )
        local_columns = _local_feature_columns(reader.fieldnames)
        row_count = sum(1 for _ in reader)

    if row_count < 2:
        raise ValueError("Feature CSV must contain at least two transactions")

    transaction_ids = np.empty(row_count, dtype=np.int64)
    time_steps = np.empty(row_count, dtype=np.int16)
    local_features = np.empty(
        (row_count, len(local_columns)), dtype=np.float32
    )

    with features_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader):
            if index >= row_count:
                raise ValueError("Feature CSV changed while it was being read")
            try:
                transaction_ids[index] = int(row["txId"])
                time_steps[index] = int(row["Time step"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Feature CSV contains an invalid ID or time step") from exc

            for column_index, column in enumerate(local_columns):
                raw = row.get(column, "")
                if raw is None or not raw.strip():
                    local_features[index, column_index] = np.nan
                    continue
                try:
                    value = float(raw)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError(f"Non-numeric value in {column}") from exc
                if math.isinf(value):
                    raise ValueError(f"Infinite value in {column}")
                local_features[index, column_index] = value

        if index + 1 != row_count:
            raise ValueError("Feature CSV row count changed while it was being read")

    if len(set(transaction_ids.tolist())) != row_count:
        raise ValueError("Feature CSV transaction IDs must be unique")
    if np.any(time_steps < 1):
        raise ValueError("Time steps must be positive integers")

    class_map = _read_classes(classes_path)
    labels = np.asarray(
        [class_map.get(int(transaction_id), 3) for transaction_id in transaction_ids],
        dtype=np.int8,
    )
    index_by_id = {
        int(transaction_id): index
        for index, transaction_id in enumerate(transaction_ids)
    }

    sources = []
    targets = []
    relation_types = []
    skipped_missing_node_edges = 0
    skipped_same_time_edges = 0

    with edges_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        _required_columns(reader.fieldnames, ("txId1", "txId2"), edges_path.name)
        for row in reader:
            try:
                left_id = int(row["txId1"])
                right_id = int(row["txId2"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Edge CSV contains an invalid transaction ID") from exc

            left = index_by_id.get(left_id)
            right = index_by_id.get(right_id)
            if left is None or right is None:
                skipped_missing_node_edges += 1
                continue

            left_time = int(time_steps[left])
            right_time = int(time_steps[right])
            if left_time == right_time:
                skipped_same_time_edges += 1
                continue

            if left_time < right_time:
                source, target, relation = left, right, 0
            else:
                source, target, relation = right, left, 1
            sources.append(source)
            targets.append(target)
            relation_types.append(relation)

    if not sources:
        raise ValueError("No strictly time-directed edges remain after validation")

    edge_index = np.asarray([sources, targets], dtype=np.int64)
    edge_type = np.asarray(relation_types, dtype=np.int64)
    if not np.isfinite(local_features[~np.isnan(local_features)]).all():
        raise ValueError("Local features must be finite or missing")

    return EllipticGraphData(
        transaction_ids=transaction_ids,
        time_steps=time_steps,
        labels=labels,
        local_features=local_features,
        edge_index=edge_index,
        edge_type=edge_type,
        local_feature_columns=tuple(local_columns),
        skipped_missing_node_edges=skipped_missing_node_edges,
        skipped_same_time_edges=skipped_same_time_edges,
    )


def _make_temporal_model(torch, architecture, input_dim, hidden_channels):
    from torch import nn
    from torch.nn import functional as F

    relation_count = 2

    class DirectedGCNLayer(nn.Module):
        def __init__(self, in_channels, out_channels):
            super().__init__()
            self.linear = nn.Linear(in_channels, out_channels, bias=False)
            self.bias = nn.Parameter(torch.zeros(out_channels))

        def forward(self, x, edge_index, edge_type):
            del edge_type
            node_count = x.shape[0]
            loops = torch.arange(node_count, device=x.device)
            source = torch.cat((edge_index[0], loops))
            target = torch.cat((edge_index[1], loops))

            # In-degree normalization is computed on the time-directed graph.
            # A source node's in-degree only depends on its own history, so
            # future outgoing edges cannot change a past node's representation.
            degree = torch.bincount(
                target, minlength=node_count
            ).to(x.dtype).clamp_min(1)
            normalization = degree[source].rsqrt() * degree[target].rsqrt()
            messages = self.linear(x[source])
            messages = messages * normalization.unsqueeze(1)
            output = torch.zeros(
                (node_count, messages.shape[1]),
                dtype=x.dtype,
                device=x.device,
            )
            output.index_add_(0, target, messages)
            return output + self.bias

    class DirectedRGCNLayer(nn.Module):
        def __init__(self, in_channels, out_channels):
            super().__init__()
            self.root = nn.Linear(in_channels, out_channels, bias=False)
            self.relation_weights = nn.Parameter(
                torch.empty(relation_count, in_channels, out_channels)
            )
            self.bias = nn.Parameter(torch.zeros(out_channels))
            nn.init.xavier_uniform_(self.relation_weights)

        def forward(self, x, edge_index, edge_type):
            output = self.root(x)
            for relation in range(relation_count):
                mask = edge_type == relation
                if not torch.any(mask):
                    continue
                source = edge_index[0, mask]
                target = edge_index[1, mask]
                degree = torch.bincount(
                    target, minlength=x.shape[0]
                ).clamp_min(1)
                messages = x[source] @ self.relation_weights[relation]
                messages = messages / degree[target].to(x.dtype).unsqueeze(1)
                output.index_add_(0, target, messages)
            return output + self.bias

    class DirectedGraphSAGELayer(nn.Module):
        def __init__(self, in_channels, out_channels):
            super().__init__()
            self.root = nn.Linear(in_channels, out_channels)
            self.neighbor = nn.Linear(in_channels, out_channels, bias=False)

        def forward(self, x, edge_index, edge_type):
            del edge_type
            aggregate = torch.zeros_like(x)
            if edge_index.shape[1]:
                source, target = edge_index
                aggregate.index_add_(0, target, x[source])
                degree = torch.bincount(
                    target, minlength=x.shape[0]
                ).clamp_min(1)
                aggregate = aggregate / degree.to(x.dtype).unsqueeze(1)
            return self.root(x) + self.neighbor(aggregate)

    class TransactionGraphClassifier(nn.Module):
        def __init__(self):
            super().__init__()
            if architecture == "gcn":
                layer = DirectedGCNLayer
            elif architecture == "sage":
                layer = DirectedGraphSAGELayer
            else:
                layer = DirectedRGCNLayer
            self.layer1 = layer(input_dim, hidden_channels)
            self.layer2 = layer(hidden_channels, hidden_channels)
            self.dropout = nn.Dropout(0.2)
            self.head = nn.Linear(hidden_channels, 1)

        def forward(self, features, edge_index, edge_type):
            hidden = F.relu(self.layer1(features, edge_index, edge_type))
            hidden = self.dropout(hidden)
            hidden = F.relu(self.layer2(hidden, edge_index, edge_type))
            return self.head(hidden).squeeze(1)

    return TransactionGraphClassifier()


def _ranking_metrics(y_true, scores, capacity):
    from sklearn.metrics import average_precision_score, roc_auc_score

    positives = int(np.sum(y_true))
    negatives = int(len(y_true) - positives)
    if positives == 0 or negatives == 0:
        raise ValueError("Test window must contain both licit and illicit labels")

    order = np.argsort(-scores, kind="stable")
    selected = order[: min(capacity, len(order))]
    true_positive = int(np.sum(y_true[selected]))
    false_positive = int(len(selected) - true_positive)
    return {
        "test_transactions": int(len(y_true)),
        "illicit_transactions": positives,
        "licit_transactions": negatives,
        "review_capacity": int(capacity),
        "alerts": int(len(selected)),
        "precision_at_capacity": round(
            true_positive / len(selected), 4
        ) if len(selected) else 0.0,
        "recall_at_capacity": round(true_positive / positives, 4),
        "false_positive_rate_at_capacity": round(
            false_positive / negatives, 4
        ),
        "average_precision": round(
            float(average_precision_score(y_true, scores)), 4
        ),
        "roc_auc": round(float(roc_auc_score(y_true, scores)), 4),
    }


def run_elliptic_benchmark(
    data,
    train_end_step=34,
    review_capacity=200,
    epochs=30,
    hidden_channels=32,
    seed=19,
):
    """Compare temporal GCN/R-GCN with local-feature Logistic Regression.

    Train labels use only time steps <= train_end_step. Test labels use only
    later steps. All graph edges are directed from an earlier time step to a
    later time step; equal-time edges are excluded by the loader. Consequently,
    future transaction features cannot send messages into past representations.
    """
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError(
            'Install graph dependencies with "python -m pip install -e .[gnn]".'
        ) from exc

    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    if isinstance(train_end_step, bool) or not isinstance(train_end_step, int) or train_end_step < 1:
        raise ValueError("train_end_step must be a positive integer")
    if isinstance(review_capacity, bool) or not isinstance(review_capacity, int) or review_capacity < 1:
        raise ValueError("review_capacity must be a positive integer")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 500:
        raise ValueError("epochs must be an integer between 1 and 500")
    if isinstance(hidden_channels, bool) or not isinstance(hidden_channels, int) or hidden_channels < 2:
        raise ValueError("hidden_channels must be an integer of at least 2")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    known_label = np.isin(data.labels, (1, 2))
    train_mask = (data.time_steps <= train_end_step) & known_label
    test_mask = (data.time_steps > train_end_step) & known_label
    if not np.any(train_mask) or not np.any(test_mask):
        raise ValueError("The temporal split must contain labelled train and test transactions")

    train_y = (data.labels[train_mask] == 1).astype(np.int64)
    test_y = (data.labels[test_mask] == 1).astype(np.int64)
    if len(np.unique(train_y)) != 2:
        raise ValueError("Training window must contain both licit and illicit transactions")
    if len(np.unique(test_y)) != 2:
        raise ValueError("Test window must contain both licit and illicit transactions")

    # Fit both imputation and scaling on the training time window only. Unknown
    # nodes in that same history can be used unsupervised; later steps are not.
    history_mask = data.time_steps <= train_end_step
    imputer = SimpleImputer(strategy="median", keep_empty_features=True)
    scaler = StandardScaler()
    history_imputed = imputer.fit_transform(data.local_features[history_mask])
    scaler.fit(history_imputed)
    features_imputed = imputer.transform(data.local_features)
    features_scaled = scaler.transform(features_imputed).astype(np.float32)
    if not np.isfinite(features_scaled).all():
        raise ValueError("Preprocessed local features must be finite")

    torch.manual_seed(seed)
    x = torch.tensor(features_scaled, dtype=torch.float32)
    edge_index = torch.tensor(data.edge_index, dtype=torch.long)
    edge_type = torch.tensor(data.edge_type, dtype=torch.long)
    train_indices = torch.tensor(np.flatnonzero(train_mask), dtype=torch.long)
    test_indices = torch.tensor(np.flatnonzero(test_mask), dtype=torch.long)
    train_targets = torch.tensor(train_y, dtype=torch.float32)

    positive_count = int(np.sum(train_y))
    negative_count = int(len(train_y) - positive_count)
    positive_weight = torch.tensor(
        [negative_count / positive_count], dtype=torch.float32
    )
    loss_function = torch.nn.BCEWithLogitsLoss(pos_weight=positive_weight)

    graph_results = {}
    for architecture in ("gcn", "sage", "rgcn"):
        model = _make_temporal_model(
            torch, architecture, x.shape[1], hidden_channels
        )
        optimizer = torch.optim.Adam(
            model.parameters(), lr=0.005, weight_decay=1e-4
        )
        model.train()
        for _ in range(epochs):
            optimizer.zero_grad()
            logits = model(x, edge_index, edge_type)
            loss = loss_function(logits[train_indices], train_targets)
            if not torch.isfinite(loss):
                raise ValueError("Elliptic++ graph model produced non-finite loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=2.0)
            optimizer.step()

        model.eval()
        with torch.no_grad():
            scores = torch.sigmoid(
                model(x, edge_index, edge_type)[test_indices]
            ).cpu().numpy()
        result_name = "graphsage" if architecture == "sage" else architecture
        graph_results[result_name] = _ranking_metrics(
            test_y, scores, review_capacity
        )

    local_model = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=seed,
    )
    local_model.fit(features_scaled[train_mask], train_y)
    local_scores = local_model.predict_proba(
        features_scaled[test_mask]
    )[:, 1]
    graph_results["local_feature_logistic_regression"] = _ranking_metrics(
        test_y, local_scores, review_capacity
    )

    return {
        "dataset": "Elliptic++ Transactions",
        "seed": seed,
        "protocol": {
            "train_time_steps": f"1-{train_end_step}",
            "test_time_steps": f"{train_end_step + 1}-{int(np.max(data.time_steps))}",
            "label_classes": {"illicit": 1, "licit": 2, "unknown_excluded_from_loss_and_metrics": 3},
            "unknown_nodes_used_for_message_passing": True,
            "local_features_only": True,
            "imputer_and_scaler_fit_on_training_history_only": True,
            "messages_directed_from_earlier_to_later_steps": True,
            "same_time_edges_excluded": True,
        },
        "data": {
            "transactions": int(len(data.transaction_ids)),
            "local_feature_count": int(data.local_features.shape[1]),
            "directed_past_edges": int(data.edge_index.shape[1]),
            "skipped_missing_node_edges": int(data.skipped_missing_node_edges),
            "skipped_same_time_edges": int(data.skipped_same_time_edges),
            "training_labelled_transactions": int(np.sum(train_mask)),
            "training_illicit": positive_count,
            "training_licit": negative_count,
            "test_labelled_transactions": int(np.sum(test_mask)),
            "test_illicit": int(np.sum(test_y)),
            "test_licit": int(len(test_y) - np.sum(test_y)),
        },
        "epochs": epochs,
        "hidden_channels": hidden_channels,
        "review_capacity": review_capacity,
        "models": graph_results,
        "limitations": [
            "Elliptic++ models Bitcoin transaction flows, not customer payment accounts.",
            "Unknown-class transactions contribute node features and graph messages but not supervised loss or metrics.",
            "This experiment evaluates transaction-node classification and does not validate PayPal or card/UPI fraud performance.",
        ],
    }
