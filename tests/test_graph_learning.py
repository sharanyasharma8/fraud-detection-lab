import math

import pytest

torch = pytest.importorskip("torch")

from fraudlab.graph_learning import (
    RELATION_NAMES,
    _graph_without_relations,
    build_temporal_hetero_graph,
    run_gnn_experiment,
)
from fraudlab.generator import make_dataset


def _events(data):
    return {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }


def test_graph_excludes_same_timestamp_and_future_events():
    events = {
        "auth_events": [
            {"ts": 90, "user_id": 1, "device_id": "known", "event_type": "login_ok"},
            {"ts": 100, "user_id": 2, "device_id": "boundary", "event_type": "login_ok"},
            {"ts": 110, "user_id": 3, "device_id": "future", "event_type": "login_ok"},
        ],
        "beneficiaries": [
            {"user_id": 1, "payee_key": "old_payee", "added_ts": 80},
            {"user_id": 2, "payee_key": "boundary_payee", "added_ts": 100},
        ],
        "referrals": [
            {"referral_id": "old", "referrer_user_id": 1, "referred_user_id": 2, "ts": 95},
            {"referral_id": "boundary", "referrer_user_id": 2, "referred_user_id": 3, "ts": 100},
        ],
        "transactions": [
            {
                "txn_id": "old_tx", "ts": 99, "user_id": 1,
                "txn_type": "upi_transfer", "amount": 20,
                "device_id": "known", "payee_key": "old_payee",
                "counterparty_user_id": 2,
            },
            {
                "txn_id": "boundary_tx", "ts": 100, "user_id": 2,
                "txn_type": "upi_transfer", "amount": 30,
                "device_id": "boundary", "payee_key": "boundary_payee",
                "counterparty_user_id": 3,
            },
            {
                "txn_id": "future_tx", "ts": 110, "user_id": 3,
                "txn_type": "upi_transfer", "amount": 40,
                "device_id": "future", "payee_key": "future_payee",
                "counterparty_user_id": None,
            },
        ],
    }

    graph = build_temporal_hetero_graph(events, cutoff_ts=100)

    assert graph.historical_transaction_count == 1
    assert graph.historical_auth_count == 1
    assert graph.node_counts == {
        "account": 2,
        "transaction": 1,
        "device": 1,
        "payee": 1,
    }
    assert set(graph.account_to_index) == {1, 2}
    assert graph.edge_counts["account_initiated_transaction"] == 1
    assert graph.edge_counts["account_referred_account"] == 1
    assert "transaction_used_device" in graph.edge_counts
    assert graph.cutoff_ts == 100


def test_future_data_cannot_change_a_frozen_graph_snapshot():
    events = {
        "auth_events": [
            {"ts": 10, "user_id": 1, "device_id": "d1", "event_type": "login_ok"},
        ],
        "beneficiaries": [
            {"user_id": 1, "payee_key": "p1", "added_ts": 11},
        ],
        "referrals": [],
        "transactions": [
            {
                "txn_id": "past", "ts": 20, "user_id": 1,
                "txn_type": "pay", "amount": 15,
                "device_id": "d1", "payee_key": "p1",
                "counterparty_user_id": None,
            },
        ],
    }
    before = build_temporal_hetero_graph(events, cutoff_ts=30)
    events["auth_events"].append(
        {"ts": 40, "user_id": 2, "device_id": "future_device", "event_type": "login_ok"}
    )
    events["beneficiaries"].append(
        {"user_id": 2, "payee_key": "future_payee", "added_ts": 40}
    )
    events["transactions"].append({
        "txn_id": "future", "ts": 50, "user_id": 2,
        "txn_type": "pay", "amount": 10_000,
        "device_id": "future_device", "payee_key": "future_payee",
        "counterparty_user_id": 1,
    })
    after = build_temporal_hetero_graph(events, cutoff_ts=30)

    assert torch.equal(before.node_features, after.node_features)
    assert torch.equal(before.edge_index, after.edge_index)
    assert torch.equal(before.edge_type, after.edge_type)
    assert before.account_to_index == after.account_to_index


def test_graph_tensors_are_finite_and_relations_are_typed():
    data = make_dataset(19, user_count=238)
    graph = build_temporal_hetero_graph(
        _events(data),
        cutoff_ts=1_735_689_600 + 15 * 86_400,
    )

    assert graph.node_features.shape[1] == 12
    assert torch.isfinite(graph.node_features).all()
    assert graph.edge_index.shape[0] == 2
    assert graph.edge_type.shape[0] == graph.edge_index.shape[1]
    assert len(graph.relation_names) == len(RELATION_NAMES)
    assert set(graph.edge_type.tolist()).issubset(set(range(len(RELATION_NAMES))))
    assert sum(graph.edge_counts.values()) == graph.edge_index.shape[1]


def test_graph_ablation_removes_both_directions_of_selected_relations():
    data = make_dataset(19, user_count=238)
    graph = build_temporal_hetero_graph(
        _events(data),
        cutoff_ts=1_735_689_600 + 15 * 86_400,
    )
    without_devices = _graph_without_relations(
        graph,
        ("transaction_used_device", "device_used_by_transaction",
         "account_authenticated_with_device", "device_authenticated_account"),
        {"account": (6, 11), "device": (4, 5, 6)},
    )
    without_payees = _graph_without_relations(
        graph,
        ("transaction_paid_payee", "payee_received_transaction",
         "account_added_payee", "payee_added_by_account"),
        {"account": (10,), "payee": (4, 5, 6)},
    )
    without_transfers = _graph_without_relations(
        graph,
        ("account_transferred_to_account", "account_received_transfer_from_account"),
        {"account": (8, 9)},
    )

    account_nodes = [
        index for index, node_type in enumerate(graph.node_types)
        if node_type == "account"
    ]
    device_nodes = [
        index for index, node_type in enumerate(graph.node_types)
        if node_type == "device"
    ]
    payee_nodes = [
        index for index, node_type in enumerate(graph.node_types)
        if node_type == "payee"
    ]
    assert torch.all(without_devices.node_features[account_nodes][:, [6, 11]] == 0)
    assert torch.all(without_devices.node_features[device_nodes][:, 4:7] == 0)
    assert torch.all(without_payees.node_features[account_nodes][:, [10]] == 0)
    assert torch.all(without_payees.node_features[payee_nodes][:, 4:7] == 0)
    assert torch.all(without_transfers.node_features[account_nodes][:, [8, 9]] == 0)

    assert without_devices.edge_counts["transaction_used_device"] == 0
    assert without_devices.edge_counts["device_used_by_transaction"] == 0
    assert without_devices.edge_counts["account_authenticated_with_device"] == 0
    assert without_devices.edge_counts["device_authenticated_account"] == 0
    assert without_devices.edge_counts["account_initiated_transaction"] == (
        graph.edge_counts["account_initiated_transaction"]
    )
    assert without_devices.edge_index.shape[1] < graph.edge_index.shape[1]


def test_gnn_experiment_uses_separate_temporal_windows_and_returns_baselines():
    data = make_dataset(19, user_count=238)
    result = run_gnn_experiment(
        _events(data),
        data["labels"],
        seed=19,
        graph_share=0.4,
        train_share=0.5,
        review_capacity=10,
        epochs=2,
        hidden_channels=8,
        include_ablations=True,
    )

    assert result["graph"]["labels_used"] is False
    assert result["graph"]["strictly_pre_cutoff"] is True
    assert result["labels_used_for_training"] is True
    assert result["graph"]["historical_transactions"] > 0
    assert result["training"]["fraud_transactions"] > 0
    assert result["training"]["legitimate_transactions"] > 0
    assert result["test"]["transactions"] > 0
    assert result["training"]["end_ts"] < result["test"]["start_ts"]
    assert set(result["models"]) == {
        "gcn",
        "graphsage",
        "rgcn",
        "rgcn_without_device_relations",
        "rgcn_without_payee_relations",
        "rgcn_without_transfer_relations",
        "engineered_feature_logistic_regression",
        "gradient_boosting",
        "rules_v2",
    }
    assert result["edge_ablations_enabled"] is True
    for metrics in result["models"].values():
        assert metrics["alerts"] <= 10
        assert "precision_at_capacity" in metrics
        assert "scenario_recall_at_capacity" in metrics
        assert set(metrics["ranking"]) == {"average_precision", "roc_auc"}
        assert all(math.isfinite(value) for value in (
            metrics["precision_at_capacity"],
            metrics["recall_at_capacity"],
            metrics["false_positive_rate_at_capacity"],
            metrics["ranking"]["average_precision"],
            metrics["ranking"]["roc_auc"],
        ))


def test_graph_experiment_rejects_labels_embedded_in_event_tables():
    data = make_dataset(19, user_count=238)
    events = _events(data)
    events["labels"] = data["labels"]

    with pytest.raises(ValueError, match="separate"):
        run_gnn_experiment(events, [], epochs=1)
