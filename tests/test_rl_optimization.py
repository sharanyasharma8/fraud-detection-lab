import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("gymnasium")

from fraudlab.generator import make_dataset
from fraudlab.rl_optimization import (
    ACTION_NAMES,
    InvestigationBudgetEnv,
    run_rl_experiment,
)


def _events(data):
    return {
        key: data[key]
        for key in ("auth_events", "beneficiaries", "transactions", "referrals")
    }


def test_environment_exposes_no_labels_and_spends_budget_sequentially():
    rows = [
        {"txn_id": "fraud_tx", "user_id": 9, "amount": 1200, "network_component_size": 4},
        {"txn_id": "followup_fraud", "user_id": 9, "amount": 900, "network_component_size": 4},
        {"txn_id": "legit_tx", "user_id": 10, "amount": 250, "network_component_size": 1},
    ]
    states = np.asarray([[0.8, 1.0], [0.7, 1.0], [0.1, 0.0]], dtype=np.float32)
    env = InvestigationBudgetEnv(
        rows,
        {"fraud_tx": "mule_network", "followup_fraud": "mule_network"},
        states,
        budget=1,
        seed=3,
    )

    observation, info = env.reset()
    assert observation.shape == (7,)
    assert info["remaining_budget"] == 1
    assert not hasattr(observation, "labels")

    next_observation, reward, terminated, truncated, first_info = env.step(3)
    assert first_info["action"] == "hold"
    assert first_info["requested_action_index"] == 3
    assert first_info["action_index"] == 3
    assert first_info["intervention_used"] is True
    assert first_info["budget_used"] == 1
    assert first_info["account_held"] is True
    assert reward > 0
    assert not terminated
    assert not truncated
    assert next_observation[-5] == 0.0
    assert next_observation[-3] == 1.0

    _, second_reward, terminated, _, second_info = env.step(2)
    assert second_info["action"] == "hold"
    assert second_info["requested_action_index"] == 2
    assert second_info["action_index"] == 3
    assert second_info["learning_action_index"] == 3
    assert second_info["automatic_control"] is True
    assert second_info["intervention_used"] is False
    assert second_info["budget_used"] == 1
    assert second_reward > 0
    assert not terminated

    _, third_reward, terminated, _, third_info = env.step(1)
    assert third_info["action"] == "allow"
    assert third_info["requested_action_index"] == 1
    assert third_info["action_index"] == 0
    assert third_info["invalid_intervention"] is True
    assert third_info["budget_used"] == 1
    assert third_reward < 0
    assert terminated
    with pytest.raises(RuntimeError, match="Episode is complete"):
        env.step(0)


def test_environment_rejects_non_finite_state_inputs():
    rows = [{"txn_id": "one", "user_id": 1, "amount": 1}]
    with pytest.raises(ValueError, match="finite"):
        InvestigationBudgetEnv(rows, {}, [[float("nan")]], budget=1)


def test_rl_experiment_trains_and_compares_sequential_policies():
    data = make_dataset(19, user_count=238)
    result = run_rl_experiment(
        _events(data),
        data["labels"],
        seed=19,
        graph_share=0.4,
        train_share=0.5,
        budget_fraction=0.05,
        gnn_epochs=2,
        hidden_channels=8,
        q_episodes=1,
        dqn_episodes=1,
    )

    assert result["graph"]["labels_used"] is False
    assert result["graph"]["strictly_pre_cutoff"] is True
    assert result["labels_used_for_training"] is True
    assert result["evaluation_feedback"]["holdout_labels_in_observations"] is False
    assert result["evaluation_feedback"]["holdout_labels_used_for_post_action_outcomes"] is True
    assert result["evaluation_feedback"]["holdout_labels_used_for_policy_updates"] is False
    assert result["intervention_assumptions"]["manual_review_is_oracle_adjudication"] is True
    assert result["intervention_assumptions"]["fraud_step_up_success_rate"] == 0.8
    assert result["intervention_assumptions"]["legitimate_step_up_verification_rate"] == 0.98
    assert result["training"]["fraud_transactions"] > 0
    assert result["training"]["legitimate_transactions"] > 0
    assert result["test"]["transactions"] > 0
    assert result["action_space"] == list(ACTION_NAMES)
    assert "discretized R-GCN risk score" in result["state_components"]["tabular_q_learning"]
    assert "R-GCN account embedding" not in result["state_components"]["tabular_q_learning"]
    assert "R-GCN account embedding" in result["state_components"]["dqn"]
    assert "standardized point-in-time transaction features" in result["state_components"]["dqn"]
    assert set(result["policies"]) == {
        "tabular_q_learning", "dqn", "gnn_top_k_review", "rules_v2"
    }
    for name in ("tabular_q_learning", "dqn"):
        policy = result["policies"][name]
        assert policy["budget_used"] <= policy["budget"]
        assert sum(policy["action_counts"].values()) == result["test"]["transactions"]
        assert policy["metrics"]["alerts"] <= policy["budget"]
        assert np.isfinite(policy["total_simulated_reward"])
    for name in ("gnn_top_k_review", "rules_v2"):
        assert result["policies"][name]["metrics"]["alerts"] <= (
            result["policies"][name]["budget"]
        )
