import csv

import pytest

torch = pytest.importorskip("torch")

from fraudlab.elliptic_benchmark import (
    _make_temporal_model,
    load_elliptic_dataset,
    run_elliptic_benchmark,
)


def _write_csv(path, headers, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _dataset_files(tmp_path):
    features = tmp_path / "txs_features.csv"
    classes = tmp_path / "txs_classes.csv"
    edges = tmp_path / "txs_edgelist.csv"

    rows = [
        {"txId": 101, "Time step": 1, "Local_feature_1": 0.1, "Local_feature_2": 1.0},
        {"txId": 102, "Time step": 2, "Local_feature_1": 0.2, "Local_feature_2": 1.1},
        {"txId": 103, "Time step": 3, "Local_feature_1": 0.3, "Local_feature_2": ""},
        {"txId": 104, "Time step": 34, "Local_feature_1": 0.4, "Local_feature_2": 1.3},
        {"txId": 105, "Time step": 35, "Local_feature_1": 0.5, "Local_feature_2": 1.4},
        {"txId": 106, "Time step": 36, "Local_feature_1": 0.6, "Local_feature_2": 1.5},
        {"txId": 107, "Time step": 49, "Local_feature_1": 0.7, "Local_feature_2": 1.6},
    ]
    _write_csv(
        features,
        ["txId", "Time step", "Local_feature_1", "Local_feature_2",
         "Aggregate_feature_1", "in_BTC_mean"],
        [
            {**row, "Aggregate_feature_1": 99_999, "in_BTC_mean": 88_888}
            for row in rows
        ],
    )
    _write_csv(
        classes,
        ["txId", "class"],
        [
            {"txId": 101, "class": 1},
            {"txId": 102, "class": 2},
            {"txId": 103, "class": 3},
            {"txId": 104, "class": 2},
            {"txId": 105, "class": 1},
            {"txId": 106, "class": 2},
            {"txId": 107, "class": 3},
        ],
    )
    _write_csv(
        edges,
        ["txId1", "txId2"],
        [
            {"txId1": 101, "txId2": 102},
            {"txId1": 103, "txId2": 104},
            {"txId1": 104, "txId2": 105},
            {"txId1": 106, "txId2": 105},
            {"txId1": 105, "txId2": 106},
            {"txId1": 106, "txId2": 107},
            {"txId1": 101, "txId2": 107},
            {"txId1": 102, "txId2": 104},
            {"txId1": 103, "txId2": 103},
            {"txId1": 999, "txId2": 101},
        ],
    )
    return features, classes, edges


def test_loader_keeps_local_features_and_builds_only_past_directed_edges(tmp_path):
    features_path, classes_path, edges_path = _dataset_files(tmp_path)
    data = load_elliptic_dataset(features_path, classes_path, edges_path)

    assert data.local_features.shape == (7, 2)
    assert data.local_feature_columns == ("Local_feature_1", "Local_feature_2")
    assert data.labels.tolist() == [1, 2, 3, 2, 1, 2, 3]
    assert data.skipped_same_time_edges == 1
    assert data.skipped_missing_node_edges == 1
    assert data.edge_type.tolist().count(0) >= 1
    assert data.edge_type.tolist().count(1) == 1
    assert all(
        data.time_steps[source] < data.time_steps[target]
        for source, target in zip(data.edge_index[0], data.edge_index[1])
    )



def test_directed_gcn_does_not_propagate_future_features_to_past_nodes():
    torch.manual_seed(19)
    model = _make_temporal_model(torch, "gcn", input_dim=2, hidden_channels=8)
    model.eval()
    features = torch.tensor(
        [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]],
        dtype=torch.float32,
    )
    # Nodes 0 and 1 are historical; nodes 2 and 3 are later.
    edge_index = torch.tensor(
        [[0, 1, 0, 2], [1, 2, 3, 3]], dtype=torch.long
    )
    edge_type = torch.zeros(edge_index.shape[1], dtype=torch.long)

    with torch.no_grad():
        original_scores = model(features, edge_index, edge_type)[:2]
        changed_features = features.clone()
        changed_features[2:] = changed_features[2:] + 1000.0
        changed_scores = model(changed_features, edge_index, edge_type)[:2]

    torch.testing.assert_close(original_scores, changed_scores)

def test_external_benchmark_uses_temporal_holdout_and_returns_comparisons(tmp_path):
    features_path, classes_path, edges_path = _dataset_files(tmp_path)
    data = load_elliptic_dataset(features_path, classes_path, edges_path)
    result = run_elliptic_benchmark(
        data,
        train_end_step=34,
        review_capacity=2,
        epochs=1,
        hidden_channels=8,
        seed=19,
    )

    assert result["data"]["transactions"] == 7
    assert result["data"]["local_feature_count"] == 2
    assert result["data"]["training_labelled_transactions"] == 3
    assert result["data"]["training_illicit"] == 1
    assert result["data"]["training_licit"] == 2
    assert result["data"]["test_labelled_transactions"] == 2
    assert result["data"]["test_illicit"] == 1
    assert result["data"]["test_licit"] == 1
    assert result["protocol"]["local_features_only"] is True
    assert result["protocol"]["imputer_and_scaler_fit_on_training_history_only"] is True
    assert result["protocol"]["messages_directed_from_earlier_to_later_steps"] is True
    assert set(result["models"]) == {
        "gcn", "graphsage", "rgcn", "local_feature_logistic_regression"
    }
    for metrics in result["models"].values():
        assert metrics["alerts"] <= 2
        assert 0 <= metrics["precision_at_capacity"] <= 1
        assert 0 <= metrics["recall_at_capacity"] <= 1
        assert 0 <= metrics["average_precision"] <= 1
        assert 0 <= metrics["roc_auc"] <= 1


def test_loader_rejects_duplicate_transaction_ids(tmp_path):
    features_path, classes_path, edges_path = _dataset_files(tmp_path)
    with features_path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "txId", "Time step", "Local_feature_1", "Local_feature_2",
                "Aggregate_feature_1", "in_BTC_mean",
            ],
        )
        writer.writerow({
            "txId": 101, "Time step": 1,
            "Local_feature_1": 0.1, "Local_feature_2": 1.0,
            "Aggregate_feature_1": 0, "in_BTC_mean": 0,
        })
    with pytest.raises(ValueError, match="must be unique"):
        load_elliptic_dataset(features_path, classes_path, edges_path)
