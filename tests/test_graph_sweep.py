import pytest

torch = pytest.importorskip("torch")

from fraudlab.graph_sweep import run_gnn_sweep


def test_multi_seed_sweep_aggregates_fixed_capacity_results():
    result = run_gnn_sweep(
        seeds=(19, 23),
        user_count=238,
        graph_share=0.4,
        train_share=0.5,
        review_capacity=8,
        epochs=1,
        hidden_channels=8,
    )

    assert result["seeds"] == [19, 23]
    assert result["review_capacity"] == 8
    assert len(result["per_seed"]) == 2
    assert set(result["summary"]) == {
        "gcn",
        "graphsage",
        "rgcn",
        "engineered_feature_logistic_regression",
        "gradient_boosting",
        "rules_v2",
    }
    for metrics in result["summary"].values():
        precision = metrics["precision_at_capacity"]
        recall = metrics["recall_at_capacity"]
        assert precision["runs"] == 2
        assert recall["runs"] == 2
        assert 0 <= precision["mean"] <= 1
        assert 0 <= recall["mean"] <= 1
        assert precision["std"] >= 0
        assert recall["std"] >= 0


@pytest.mark.parametrize("seeds", [(19,), (19, 19), (True, 23)])
def test_multi_seed_sweep_rejects_invalid_seed_sets(seeds):
    with pytest.raises(ValueError):
        run_gnn_sweep(seeds=seeds, user_count=238, epochs=1, hidden_channels=8)
