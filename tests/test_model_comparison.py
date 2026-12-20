import pytest

from fraudlab.generator import make_dataset
from fraudlab.model_comparison import compare_models


def _events(data):
    return {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }


def test_models_compare_on_a_separate_seed():
    train = make_dataset(7)
    test = make_dataset(19)
    result = compare_models(
        _events(train),
        train["labels"],
        _events(test),
        test["labels"],
        train_seed=7,
        test_seed=19,
        review_capacity=20,
    )

    assert result["training"]["fraud_transactions"] > 0
    assert result["test"]["fraud_transactions"] > 0
    assert result["labels_used_for_training"] is True
    assert set(result["models"]) == {
        "logistic_regression", "gradient_boosting", "rules_v2"
    }
    for metrics in result["models"].values():
        assert metrics["alerts"] <= 20
        assert "precision_at_capacity" in metrics
        assert "scenario_recall_at_capacity" in metrics


def test_model_comparison_rejects_same_seed():
    data = make_dataset(7)
    with pytest.raises(ValueError, match="different"):
        compare_models(
            _events(data), data["labels"],
            _events(data), data["labels"],
            train_seed=7, test_seed=7,
        )
