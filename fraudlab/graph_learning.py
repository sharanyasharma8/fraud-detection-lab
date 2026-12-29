"""Temporal heterogeneous graph learning for fraud-risk ranking.

The graph is a frozen, pre-prediction snapshot. Supervised transaction examples
are taken only after that snapshot, so no future event or evaluation label can
enter the graph encoder.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import math

from fraudlab.anomaly import (
    FEATURE_KEYS,
    SPEND_TYPES,
    _capacity_metrics,
    _event_transaction_ids,
    _label_map,
    _matrix,
)
from fraudlab.features import build_features
from fraudlab.policy import apply_policy
from fraudlab.rules import score_transaction


RELATION_NAMES = (
    "account_initiated_transaction",
    "transaction_initiated_by_account",
    "transaction_used_device",
    "device_used_by_transaction",
    "transaction_paid_payee",
    "payee_received_transaction",
    "account_authenticated_with_device",
    "device_authenticated_account",
    "account_transferred_to_account",
    "account_received_transfer_from_account",
    "account_referred_account",
    "account_referred_by_account",
    "account_added_payee",
    "payee_added_by_account",
)

NODE_FEATURE_DIM = 12
NODE_TYPE_INDEX = {"account": 0, "transaction": 1, "device": 2, "payee": 3}


@dataclass(frozen=True)
class TemporalGraph:
    node_features: object
    edge_index: object
    edge_type: object
    node_types: tuple
    relation_names: tuple
    account_to_index: dict
    cutoff_ts: int
    node_counts: dict
    edge_counts: dict
    historical_transaction_count: int
    historical_auth_count: int


def _torch():
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError(
            'Graph learning requires PyTorch. Install with "python -m pip install -e .[gnn]".'
        ) from exc
    return torch


def _finite_number(value, field):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(result):
        raise ValueError(f"{field} must be finite")
    return result


def _log1p(value):
    return math.log1p(max(0.0, _finite_number(value, "graph feature")))


def _node_vector(node_type, metrics=()):
    values = [0.0] * NODE_FEATURE_DIM
    values[NODE_TYPE_INDEX[node_type]] = 1.0
    for index, value in enumerate(metrics[: NODE_FEATURE_DIM - 4], start=4):
        values[index] = _finite_number(value, "graph node feature")
    return values


def build_temporal_hetero_graph(events, cutoff_ts):
    """Build a typed graph containing only observations strictly before cutoff_ts.

    Node IDs are local to this snapshot. Numeric IDs are used only for lookup;
    they are never included as model features.
    """
    torch = _torch()
    _event_transaction_ids(events)
    if isinstance(cutoff_ts, bool) or not isinstance(cutoff_ts, int):
        raise ValueError("cutoff_ts must be an integer Unix timestamp")

    auth = [row for row in events["auth_events"] if row["ts"] < cutoff_ts]
    beneficiaries = [
        row for row in events["beneficiaries"] if row["added_ts"] < cutoff_ts
    ]
    referrals = [row for row in events["referrals"] if row["ts"] < cutoff_ts]
    transactions = sorted(
        (row for row in events["transactions"] if row["ts"] < cutoff_ts),
        key=lambda row: (row["ts"], row["txn_id"]),
    )

    account_ids = set()
    device_ids = set()
    payee_ids = set()
    for row in auth:
        account_ids.add(row["user_id"])
        if row.get("device_id"):
            device_ids.add(row["device_id"])
    for row in beneficiaries:
        account_ids.add(row["user_id"])
        payee_ids.add(row["payee_key"])
    for row in referrals:
        account_ids.add(row["referrer_user_id"])
        account_ids.add(row["referred_user_id"])
    for row in transactions:
        account_ids.add(row["user_id"])
        if row.get("counterparty_user_id") is not None:
            account_ids.add(row["counterparty_user_id"])
        if row.get("device_id"):
            device_ids.add(row["device_id"])
        if row.get("payee_key"):
            payee_ids.add(row["payee_key"])

    account_ids = sorted(account_ids)
    transaction_ids = [row["txn_id"] for row in transactions]
    device_ids = sorted(device_ids)
    payee_ids = sorted(payee_ids)

    account_index = {value: index for index, value in enumerate(account_ids)}
    transaction_offset = len(account_ids)
    transaction_index = {
        value: transaction_offset + index
        for index, value in enumerate(transaction_ids)
    }
    device_offset = transaction_offset + len(transaction_ids)
    device_index = {
        value: device_offset + index for index, value in enumerate(device_ids)
    }
    payee_offset = device_offset + len(device_ids)
    payee_index = {
        value: payee_offset + index for index, value in enumerate(payee_ids)
    }

    account_transactions = Counter()
    account_amounts = Counter()
    account_devices = defaultdict(set)
    account_referrals = Counter()
    account_inbound = Counter()
    account_outbound = Counter()
    account_payees = defaultdict(set)
    account_auth = Counter()
    device_auth = Counter()
    device_accounts = defaultdict(set)
    device_transactions = Counter()
    payee_transactions = Counter()
    payee_accounts = defaultdict(set)
    payee_amounts = Counter()

    for row in auth:
        user_id = row["user_id"]
        device_id = row.get("device_id")
        account_auth[user_id] += 1
        if device_id and row.get("event_type") == "login_ok":
            account_devices[user_id].add(device_id)
            device_accounts[device_id].add(user_id)
            device_auth[device_id] += 1

    for row in beneficiaries:
        account_payees[row["user_id"]].add(row["payee_key"])
        payee_accounts[row["payee_key"]].add(row["user_id"])

    for row in referrals:
        account_referrals[row["referrer_user_id"]] += 1

    for row in transactions:
        user_id = row["user_id"]
        amount = _finite_number(row["amount"], "transaction amount")
        account_transactions[user_id] += 1
        account_amounts[user_id] += amount
        device_id = row.get("device_id")
        payee_key = row.get("payee_key")
        if device_id:
            account_devices[user_id].add(device_id)
            device_accounts[device_id].add(user_id)
            device_transactions[device_id] += 1
        if payee_key:
            account_payees[user_id].add(payee_key)
            payee_transactions[payee_key] += 1
            payee_accounts[payee_key].add(user_id)
            payee_amounts[payee_key] += amount
        counterparty = row.get("counterparty_user_id")
        if counterparty is not None and row.get("txn_type") in SPEND_TYPES:
            account_outbound[user_id] += 1
            account_inbound[counterparty] += 1

    node_features = []
    node_types = []
    for user_id in account_ids:
        node_types.append("account")
        node_features.append(_node_vector("account", (
            _log1p(account_transactions[user_id]),
            _log1p(account_amounts[user_id]),
            _log1p(len(account_devices[user_id])),
            _log1p(account_referrals[user_id]),
            _log1p(account_inbound[user_id]),
            _log1p(account_outbound[user_id]),
            _log1p(len(account_payees[user_id])),
            _log1p(account_auth[user_id]),
        )))

    for row in transactions:
        node_types.append("transaction")
        hour = (row["ts"] % 86_400) / 86_400 * (2 * math.pi)
        txn_type = row["txn_type"]
        node_features.append(_node_vector("transaction", (
            _log1p(row["amount"]),
            math.sin(hour),
            math.cos(hour),
            float(txn_type in SPEND_TYPES),
            float(txn_type == "reversal"),
            float(txn_type == "reward_credit"),
            _log1p(cutoff_ts - row["ts"]),
            0.0,
        )))

    for device_id in device_ids:
        node_types.append("device")
        node_features.append(_node_vector("device", (
            _log1p(device_auth[device_id]),
            _log1p(len(device_accounts[device_id])),
            _log1p(device_transactions[device_id]),
            0.0, 0.0, 0.0, 0.0, 0.0,
        )))

    for payee_key in payee_ids:
        node_types.append("payee")
        node_features.append(_node_vector("payee", (
            _log1p(payee_transactions[payee_key]),
            _log1p(len(payee_accounts[payee_key])),
            _log1p(payee_amounts[payee_key]),
            0.0, 0.0, 0.0, 0.0, 0.0,
        )))

    relation_index = {name: index for index, name in enumerate(RELATION_NAMES)}
    edge_pairs = {name: [] for name in RELATION_NAMES}

    def add(relation, source, target):
        edge_pairs[relation].append((source, target))

    for row in transactions:
        user_id = row["user_id"]
        user_node = account_index[user_id]
        tx_node = transaction_index[row["txn_id"]]
        add("account_initiated_transaction", user_node, tx_node)
        add("transaction_initiated_by_account", tx_node, user_node)

        device_id = row.get("device_id")
        if device_id:
            device_node = device_index[device_id]
            add("transaction_used_device", tx_node, device_node)
            add("device_used_by_transaction", device_node, tx_node)

        payee_key = row.get("payee_key")
        if payee_key:
            payee_node = payee_index[payee_key]
            add("transaction_paid_payee", tx_node, payee_node)
            add("payee_received_transaction", payee_node, tx_node)

        counterparty = row.get("counterparty_user_id")
        if counterparty is not None and row.get("txn_type") in SPEND_TYPES:
            other_node = account_index[counterparty]
            add("account_transferred_to_account", user_node, other_node)
            add("account_received_transfer_from_account", other_node, user_node)

    for row in auth:
        device_id = row.get("device_id")
        if device_id and row.get("event_type") == "login_ok":
            user_node = account_index[row["user_id"]]
            device_node = device_index[device_id]
            add("account_authenticated_with_device", user_node, device_node)
            add("device_authenticated_account", device_node, user_node)

    for row in referrals:
        referrer = account_index[row["referrer_user_id"]]
        referred = account_index[row["referred_user_id"]]
        add("account_referred_account", referrer, referred)
        add("account_referred_by_account", referred, referrer)

    for row in beneficiaries:
        account_node = account_index[row["user_id"]]
        payee_node = payee_index[row["payee_key"]]
        add("account_added_payee", account_node, payee_node)
        add("payee_added_by_account", payee_node, account_node)

    edge_indices = []
    edge_types = []
    edge_counts = {}
    for relation in RELATION_NAMES:
        pairs = edge_pairs[relation]
        edge_counts[relation] = len(pairs)
        if pairs:
            edge_indices.extend(pairs)
            edge_types.extend([relation_index[relation]] * len(pairs))

    if edge_indices:
        edge_index = torch.tensor(edge_indices, dtype=torch.long).t().contiguous()
        edge_type = torch.tensor(edge_types, dtype=torch.long)
    else:
        edge_index = torch.empty((2, 0), dtype=torch.long)
        edge_type = torch.empty((0,), dtype=torch.long)

    features_tensor = torch.tensor(node_features, dtype=torch.float32)
    if features_tensor.ndim != 2:
        features_tensor = features_tensor.reshape((-1, NODE_FEATURE_DIM))
    if not torch.isfinite(features_tensor).all():
        raise ValueError("Graph node features must be finite")

    return TemporalGraph(
        node_features=features_tensor,
        edge_index=edge_index,
        edge_type=edge_type,
        node_types=tuple(node_types),
        relation_names=RELATION_NAMES,
        account_to_index=account_index,
        cutoff_ts=cutoff_ts,
        node_counts=dict(Counter(node_types)),
        edge_counts=edge_counts,
        historical_transaction_count=len(transactions),
        historical_auth_count=len(auth),
    )



def _graph_without_relations(graph, excluded_names, feature_masks=None):
    torch = _torch()
    excluded_names = set(excluded_names)
    excluded = {
        index for index, name in enumerate(graph.relation_names)
        if name in excluded_names
    }
    mask = torch.ones(graph.edge_type.shape[0], dtype=torch.bool)
    for relation in excluded:
        mask &= graph.edge_type != relation
    edge_index = graph.edge_index[:, mask]
    edge_type = graph.edge_type[mask]
    counts = {
        name: int((edge_type == index).sum().item())
        for index, name in enumerate(graph.relation_names)
    }

    node_features = graph.node_features.clone()
    for node_index, node_type in enumerate(graph.node_types):
        for feature_index in (feature_masks or {}).get(node_type, ()):
            if not 0 <= feature_index < node_features.shape[1]:
                raise ValueError("A graph ablation feature index is out of range")
            node_features[node_index, feature_index] = 0.0

    return replace(
        graph,
        node_features=node_features,
        edge_index=edge_index,
        edge_type=edge_type,
        edge_counts=counts,
    )


def _ranking_metrics(rows, labels, scores):
    from sklearn.metrics import average_precision_score, roc_auc_score

    actual = [int(row["txn_id"] in labels) for row in rows]
    if len(set(actual)) < 2:
        return {"average_precision": None, "roc_auc": None}
    return {
        "average_precision": round(
            float(average_precision_score(actual, scores)), 4
        ),
        "roc_auc": round(float(roc_auc_score(actual, scores)), 4),
    }

def _temporal_partitions(rows, graph_share, train_share):
    for value, name in ((graph_share, "graph_share"), (train_share, "train_share")):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 < value < 1
        ):
            raise ValueError(f"{name} must be a finite number between 0 and 1")

    ordered = sorted(rows, key=lambda row: (row["ts"], row["txn_id"]))
    if len(ordered) < 5:
        raise ValueError("At least five transactions are required for graph, train and test windows")

    graph_index = max(1, min(len(ordered) - 2, int(len(ordered) * graph_share)))
    graph_cutoff = ordered[graph_index]["ts"]
    graph_rows = [row for row in ordered if row["ts"] < graph_cutoff]
    future_rows = [row for row in ordered if row["ts"] >= graph_cutoff]
    if not graph_rows or len(future_rows) < 2:
        raise ValueError("Temporal graph split must contain graph history, training and test rows")

    train_index = max(1, min(len(future_rows) - 1, int(len(future_rows) * train_share)))
    train_cutoff = future_rows[train_index]["ts"]
    train_rows = [row for row in future_rows if row["ts"] < train_cutoff]
    test_rows = [row for row in future_rows if row["ts"] >= train_cutoff]
    if not train_rows or not test_rows:
        raise ValueError("Temporal graph split must contain non-empty training and test windows")
    return graph_rows, train_rows, test_rows, graph_cutoff, train_cutoff


def _make_graph_model(torch, architecture, input_dim, hidden_channels, num_relations, feature_dim):
    from torch import nn
    from torch.nn import functional as F

    class RGCNLayer(nn.Module):
        def __init__(self, in_channels, out_channels, relation_count):
            super().__init__()
            self.root = nn.Linear(in_channels, out_channels, bias=False)
            self.relation_weights = nn.Parameter(
                torch.empty(relation_count, in_channels, out_channels)
            )
            self.bias = nn.Parameter(torch.zeros(out_channels))
            nn.init.xavier_uniform_(self.relation_weights)

        def forward(self, x, edge_index, edge_type):
            node_count = x.shape[0]
            output = self.root(x)
            for relation in range(num_relations):
                mask = edge_type == relation
                if not torch.any(mask):
                    continue
                source = edge_index[0, mask]
                target = edge_index[1, mask]
                messages = x[source] @ self.relation_weights[relation]
                degree = torch.bincount(target, minlength=node_count).clamp_min(1)
                messages = messages / degree[target].to(messages.dtype).unsqueeze(1)
                output.index_add_(0, target, messages)
            return output + self.bias

    def normalized_gcn_aggregate(x, edge_index):
        node_count = x.shape[0]
        loops = torch.arange(node_count, device=x.device)
        source = torch.cat((edge_index[0], loops))
        target = torch.cat((edge_index[1], loops))
        degree = torch.bincount(target, minlength=node_count).to(x.dtype).clamp_min(1)
        norm = degree[source].rsqrt() * degree[target].rsqrt()
        messages = x[source] * norm.unsqueeze(1)
        output = torch.zeros_like(x)
        output.index_add_(0, target, messages)
        return output

    class GCNLayer(nn.Module):
        def __init__(self, in_channels, out_channels):
            super().__init__()
            self.linear = nn.Linear(in_channels, out_channels)

        def forward(self, x, edge_index, edge_type):
            del edge_type
            return self.linear(normalized_gcn_aggregate(x, edge_index))

    class SAGELayer(nn.Module):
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

    class GraphRiskModel(nn.Module):
        def __init__(self):
            super().__init__()
            if architecture == "gcn":
                self.layer1 = GCNLayer(input_dim, hidden_channels)
                self.layer2 = GCNLayer(hidden_channels, hidden_channels)
            elif architecture == "sage":
                self.layer1 = SAGELayer(input_dim, hidden_channels)
                self.layer2 = SAGELayer(hidden_channels, hidden_channels)
            else:
                self.layer1 = RGCNLayer(input_dim, hidden_channels, num_relations)
                self.layer2 = RGCNLayer(hidden_channels, hidden_channels, num_relations)
            self.dropout = nn.Dropout(0.15)
            self.head = nn.Sequential(
                nn.Linear(hidden_channels + feature_dim, hidden_channels),
                nn.ReLU(),
                nn.Dropout(0.15),
                nn.Linear(hidden_channels, 1),
            )

        def encode(self, graph_x, edge_index, edge_type):
            hidden = F.relu(self.layer1(graph_x, edge_index, edge_type))
            hidden = self.dropout(hidden)
            return F.relu(self.layer2(hidden, edge_index, edge_type))

        def score_from_hidden(self, hidden, account_indices, transaction_features):
            known = account_indices >= 0
            safe_indices = account_indices.clamp_min(0)
            account_embedding = hidden[safe_indices]
            account_embedding = account_embedding * known.to(hidden.dtype).unsqueeze(1)
            combined = torch.cat((account_embedding, transaction_features), dim=1)
            return self.head(combined).squeeze(1)

        def forward(self, graph_x, edge_index, edge_type, account_indices, transaction_features):
            hidden = self.encode(graph_x, edge_index, edge_type)
            return self.score_from_hidden(hidden, account_indices, transaction_features)

    return GraphRiskModel()


def _fit_graph_model(
    graph,
    train_rows,
    test_rows,
    train_y,
    test_matrix,
    architecture,
    seed,
    epochs,
    hidden_channels,
    return_details=False,
):
    torch = _torch()
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    train_matrix = scaler.fit_transform(_matrix(train_rows))
    test_matrix = scaler.transform(test_matrix)
    train_features = torch.tensor(train_matrix, dtype=torch.float32)
    test_features = torch.tensor(test_matrix, dtype=torch.float32)
    labels = torch.tensor(train_y, dtype=torch.float32)

    train_users = torch.tensor(
        [graph.account_to_index.get(row["user_id"], -1) for row in train_rows],
        dtype=torch.long,
    )
    test_users = torch.tensor(
        [graph.account_to_index.get(row["user_id"], -1) for row in test_rows],
        dtype=torch.long,
    )

    torch.manual_seed(seed)
    model = _make_graph_model(
        torch,
        architecture,
        graph.node_features.shape[1],
        hidden_channels,
        len(graph.relation_names),
        len(FEATURE_KEYS) + 3,
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=1e-4)
    positive_count = sum(train_y)
    negative_count = len(train_y) - positive_count
    positive_weight = torch.tensor([negative_count / positive_count], dtype=torch.float32)
    loss_function = torch.nn.BCEWithLogitsLoss(pos_weight=positive_weight)

    model.train()
    for _ in range(epochs):
        optimizer.zero_grad()
        logits = model(
            graph.node_features,
            graph.edge_index,
            graph.edge_type,
            train_users,
            train_features,
        )
        loss = loss_function(logits, labels)
        if not torch.isfinite(loss):
            raise ValueError("Graph model training produced a non-finite loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=2.0)
        optimizer.step()

    model.eval()
    with torch.no_grad():
        hidden = model.encode(
            graph.node_features, graph.edge_index, graph.edge_type
        )
        train_logits = model.score_from_hidden(
            hidden, train_users, train_features
        )
        test_logits = model.score_from_hidden(
            hidden, test_users, test_features
        )
        train_scores = torch.sigmoid(train_logits).cpu().tolist()
        test_scores = torch.sigmoid(test_logits).cpu().tolist()

        def account_embeddings(account_indices):
            known = account_indices >= 0
            safe_indices = account_indices.clamp_min(0)
            embedded = hidden[safe_indices]
            embedded = embedded * known.to(hidden.dtype).unsqueeze(1)
            return embedded.cpu().tolist()

        train_embeddings = account_embeddings(train_users)
        test_embeddings = account_embeddings(test_users)

    all_scores = train_scores + test_scores
    if not all(math.isfinite(float(score)) for score in all_scores):
        raise ValueError("Graph model produced non-finite risk scores")
    train_ranked = sorted(
        ((row["txn_id"], float(score)) for row, score in zip(train_rows, train_scores)),
        key=lambda item: (-item[1], item[0]),
    )
    test_ranked = sorted(
        ((row["txn_id"], float(score)) for row, score in zip(test_rows, test_scores)),
        key=lambda item: (-item[1], item[0]),
    )
    if return_details:
        return {
            "train_ranked": train_ranked,
            "test_ranked": test_ranked,
            "train_risk_scores": train_scores,
            "test_risk_scores": test_scores,
            "train_account_embeddings": train_embeddings,
            "test_account_embeddings": test_embeddings,
        }
    return test_ranked


def run_gnn_experiment(
    events,
    labels,
    seed=19,
    graph_share=0.4,
    train_share=0.5,
    review_capacity=50,
    epochs=30,
    hidden_channels=24,
    include_ablations=False,
):
    """Compare graph and tabular risk ranking with the existing v2 rule queue.

    The earliest time window builds the graph. A later window supplies labelled
    training examples, and the final window is held out for evaluation. The
    graph remains frozen at its cutoff throughout supervised training/testing.
    """
    _torch()
    if not isinstance(include_ablations, bool):
        raise ValueError("include_ablations must be a boolean")
    transaction_ids = _event_transaction_ids(events)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    for value, name, minimum in (
        (review_capacity, "review_capacity", 1),
        (epochs, "epochs", 1),
        (hidden_channels, "hidden_channels", 2),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer of at least {minimum}")
    if epochs > 500:
        raise ValueError("epochs must not exceed 500")

    rows = build_features(events)
    feature_ids = [row["txn_id"] for row in rows]
    if len(feature_ids) != len(transaction_ids) or set(feature_ids) != transaction_ids:
        raise ValueError("Feature rows must map one-to-one to input transactions")

    graph_rows, train_rows, test_rows, graph_cutoff, train_cutoff = _temporal_partitions(
        rows, graph_share, train_share
    )
    graph = build_temporal_hetero_graph(events, graph_cutoff)
    if not graph.account_to_index:
        raise ValueError("The graph history must contain at least one account node")

    all_labels = _label_map(labels, transaction_ids)
    train_y = [int(row["txn_id"] in all_labels) for row in train_rows]
    positive_count = sum(train_y)
    negative_count = len(train_y) - positive_count
    if positive_count == 0 or negative_count == 0:
        raise ValueError("The supervised training window must contain fraud and legitimate transactions")

    test_ids = {row["txn_id"] for row in test_rows}
    test_labels = {
        txn_id: scenario for txn_id, scenario in all_labels.items() if txn_id in test_ids
    }
    test_matrix = _matrix(test_rows)

    results = {}

    configurations = [
        ("gcn", graph, "gcn"),
        ("graphsage", graph, "sage"),
        ("rgcn", graph, "rgcn"),
    ]
    if include_ablations:
        configurations.extend([
            (
                "rgcn_without_device_relations",
                _graph_without_relations(
                    graph,
                    (
                        "transaction_used_device",
                        "device_used_by_transaction",
                        "account_authenticated_with_device",
                        "device_authenticated_account",
                    ),
                    {"account": (6, 11), "device": (4, 5, 6)},
                ),
                "rgcn",
            ),
            (
                "rgcn_without_payee_relations",
                _graph_without_relations(
                    graph,
                    (
                        "transaction_paid_payee",
                        "payee_received_transaction",
                        "account_added_payee",
                        "payee_added_by_account",
                    ),
                    {"account": (10,), "payee": (4, 5, 6)},
                ),
                "rgcn",
            ),
            (
                "rgcn_without_transfer_relations",
                _graph_without_relations(
                    graph,
                    (
                        "account_transferred_to_account",
                        "account_received_transfer_from_account",
                    ),
                    {"account": (8, 9)},
                ),
                "rgcn",
            ),
        ])

    for result_name, model_graph, architecture in configurations:
        details = _fit_graph_model(
            model_graph,
            train_rows,
            test_rows,
            train_y,
            test_matrix,
            architecture,
            seed,
            epochs,
            hidden_channels,
            return_details=True,
        )
        metrics = _capacity_metrics(
            details["test_ranked"], test_labels, len(test_rows), review_capacity
        )
        metrics["ranking"] = _ranking_metrics(
            test_rows, test_labels, details["test_risk_scores"]
        )
        results[result_name] = metrics

    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    train_matrix = scaler.fit_transform(_matrix(train_rows))
    scaled_test_matrix = scaler.transform(test_matrix)
    transaction_model = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=seed,
    )
    transaction_model.fit(train_matrix, train_y)
    transaction_scores = transaction_model.predict_proba(scaled_test_matrix)[:, 1].tolist()
    transaction_ranked = sorted(
        ((row["txn_id"], float(score)) for row, score in zip(test_rows, transaction_scores)),
        key=lambda item: (-item[1], item[0]),
    )
    transaction_metrics = _capacity_metrics(
        transaction_ranked, test_labels, len(test_rows), review_capacity
    )
    transaction_metrics["ranking"] = _ranking_metrics(
        test_rows, test_labels, transaction_scores
    )
    results["engineered_feature_logistic_regression"] = transaction_metrics

    from sklearn.ensemble import GradientBoostingClassifier

    gradient_model = GradientBoostingClassifier(
        n_estimators=100,
        learning_rate=0.05,
        max_depth=2,
        min_samples_leaf=10,
        random_state=seed,
    )
    sample_weights = [
        len(train_y) / (2 * positive_count) if label
        else len(train_y) / (2 * negative_count)
        for label in train_y
    ]
    train_feature_matrix = _matrix(train_rows)
    test_feature_matrix = _matrix(test_rows)
    gradient_model.fit(
        train_feature_matrix, train_y, sample_weight=sample_weights
    )
    gradient_scores = gradient_model.predict_proba(test_feature_matrix)[:, 1].tolist()
    gradient_ranked = sorted(
        ((row["txn_id"], float(score)) for row, score in zip(test_rows, gradient_scores)),
        key=lambda item: (-item[1], item[0]),
    )
    gradient_metrics = _capacity_metrics(
        gradient_ranked, test_labels, len(test_rows), review_capacity
    )
    gradient_metrics["ranking"] = _ranking_metrics(
        test_rows, test_labels, gradient_scores
    )
    results["gradient_boosting"] = gradient_metrics

    rule_ranked = []
    rule_scores = []
    for row in test_rows:
        decision = apply_policy(score_transaction(row, version="v2"))
        rule_scores.append(float(decision["score"]))
        if decision["decision"] in {"review", "hold", "block"}:
            rule_ranked.append((row["txn_id"], decision["score"]))
    rule_ranked.sort(key=lambda item: (-item[1], item[0]))
    rule_metrics = _capacity_metrics(
        rule_ranked, test_labels, len(test_rows), review_capacity
    )
    rule_metrics["ranking"] = _ranking_metrics(test_rows, test_labels, rule_scores)
    results["rules_v2"] = rule_metrics

    return {
        "seed": seed,
        "split": {
            "requested_graph_share": graph_share,
            "actual_graph_share": round(len(graph_rows) / len(rows), 4),
            "requested_train_share_of_post_graph": train_share,
            "graph_cutoff_ts": graph_cutoff,
            "supervised_train_end_ts": train_cutoff,
        },
        "graph": {
            "cutoff_ts": graph.cutoff_ts,
            "historical_transactions": graph.historical_transaction_count,
            "historical_auth_events": graph.historical_auth_count,
            "node_counts": graph.node_counts,
            "edge_counts": graph.edge_counts,
            "labels_used": False,
            "strictly_pre_cutoff": True,
        },
        "training": {
            "transactions": len(train_rows),
            "fraud_transactions": positive_count,
            "legitimate_transactions": negative_count,
            "start_ts": min(row["ts"] for row in train_rows),
            "end_ts": max(row["ts"] for row in train_rows),
        },
        "test": {
            "transactions": len(test_rows),
            "fraud_transactions": len(test_labels),
            "start_ts": min(row["ts"] for row in test_rows),
            "end_ts": max(row["ts"] for row in test_rows),
        },
        "review_capacity": review_capacity,
        "epochs": epochs,
        "hidden_channels": hidden_channels,
        "edge_ablations_enabled": bool(include_ablations),
        "labels_used_for_training": True,
        "model_inputs": ["historical account graph embedding", "point-in-time transaction features"],
        "models": results,
    }
