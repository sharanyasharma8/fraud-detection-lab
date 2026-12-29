"""Sequential investigation-budget optimization with Q-learning and DQN."""

from collections import defaultdict, deque
import hashlib
import math
import random

import numpy as np

try:
    import gymnasium as gym
except ImportError as exc:
    raise RuntimeError(
        'Sequential RL requires Gymnasium. Install with "python -m pip install -e .[rl]".'
    ) from exc

from fraudlab.anomaly import (
    _capacity_metrics,
    _event_transaction_ids,
    _label_map,
    _matrix,
)
from fraudlab.features import build_features
from fraudlab.graph_learning import (
    _fit_graph_model,
    _temporal_partitions,
    build_temporal_hetero_graph,
)
from fraudlab.policy import apply_policy
from fraudlab.rules import score_transaction


ACTION_NAMES = ("allow", "review", "step_up", "hold")
FRAUD_STEP_UP_SUCCESS_RATE = 0.8
LEGIT_STEP_UP_VERIFICATION_RATE = 0.98


def _stable_fraction(value, seed):
    digest = hashlib.sha256(f"{seed}:{value}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / (2**64 - 1)


class InvestigationBudgetEnv(gym.Env):
    """A finite-horizon queue where each intervention spends scarce capacity.

    Labels are kept inside the simulator to calculate rewards. They are never
    returned in observations and are not available to the policy.
    """

    metadata = {"render_modes": []}

    def __init__(self, rows, labels, state_features, budget, seed=19):
        super().__init__()
        if not rows:
            raise ValueError("rows must not be empty")
        if isinstance(budget, bool) or not isinstance(budget, int) or not 1 <= budget <= len(rows):
            raise ValueError("budget must be an integer between one and the queue length")
        if len(state_features) != len(rows):
            raise ValueError("state_features must have one row per transaction")

        self.rows = list(rows)
        if any(not isinstance(row, dict) for row in self.rows):
            raise ValueError("Every transaction row must be a dictionary")
        transaction_ids = [row.get("txn_id") for row in self.rows]
        if any(value is None or value == "" for value in transaction_ids):
            raise ValueError("Every transaction row must include a transaction ID")
        if len(set(transaction_ids)) != len(transaction_ids):
            raise ValueError("Transaction IDs must be unique")
        if any(row.get("user_id") is None for row in self.rows):
            raise ValueError("Every transaction row must include a user ID")
        self.labels = dict(labels)
        if not set(self.labels).issubset(set(transaction_ids)):
            raise ValueError("Simulator labels must reference known transactions")
        self.state_features = np.asarray(state_features, dtype=np.float32)
        if self.state_features.ndim != 2 or not np.isfinite(self.state_features).all():
            raise ValueError("state_features must be a finite two-dimensional matrix")
        self.budget = budget
        self.seed_value = int(seed)
        self.action_space = gym.spaces.Discrete(len(ACTION_NAMES))
        self.observation_space = gym.spaces.Box(
            low=-np.inf,
            high=np.inf,
            shape=(self.state_features.shape[1] + 5,),
            dtype=np.float32,
        )
        self.held_accounts = set()
        self.mitigated_accounts = set()
        self.verified_accounts = set()
        self.position = 0
        self.remaining_budget = budget
        self.total_reward = 0.0
        self.action_counts = {name: 0 for name in ACTION_NAMES}
        self.budget_used = 0

    def _account_status(self, user_id):
        return (
            float(user_id in self.held_accounts),
            float(user_id in self.mitigated_accounts),
            float(user_id in self.verified_accounts),
        )

    def _observation(self):
        if self.position >= len(self.rows):
            base = np.zeros(self.state_features.shape[1], dtype=np.float32)
            status = (0.0, 0.0, 0.0)
        else:
            row = self.rows[self.position]
            base = self.state_features[self.position]
            status = self._account_status(row.get("user_id"))
        budget_fraction = self.remaining_budget / self.budget
        queue_fraction = self.position / max(1, len(self.rows))
        return np.concatenate((
            base,
            np.asarray([budget_fraction, queue_fraction, *status], dtype=np.float32),
        )).astype(np.float32, copy=False)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.position = 0
        self.remaining_budget = self.budget
        self.held_accounts.clear()
        self.mitigated_accounts.clear()
        self.verified_accounts.clear()
        self.total_reward = 0.0
        self.action_counts = {name: 0 for name in ACTION_NAMES}
        self.budget_used = 0
        return self._observation(), {
            "remaining_budget": self.remaining_budget,
            "queue_length": len(self.rows),
        }

    def step(self, action):
        if self.position >= len(self.rows):
            raise RuntimeError("Episode is complete; call reset() before stepping again")
        if not self.action_space.contains(action):
            raise ValueError("action must be a valid discrete action")

        row = self.rows[self.position]
        txn_id = row["txn_id"]
        user_id = row.get("user_id")
        scenario = self.labels.get(txn_id)
        is_fraud = scenario is not None
        amount = max(0.0, float(row["amount"]))
        loss_scale = min(2.5, math.log1p(amount) / 5.0)
        requested_action = int(action)
        selected_action = requested_action
        action_name = ACTION_NAMES[selected_action]
        invalid_intervention = False
        automatic_control = False
        intervention_used = False

        if user_id in self.held_accounts or user_id in self.mitigated_accounts:
            automatic_control = True
            selected_action = 3
            action_name = "hold"
            reward = (1.5 + loss_scale - 0.3) if is_fraud else -1.25
        elif selected_action != 0 and self.remaining_budget <= 0:
            invalid_intervention = True
            selected_action = 0
            action_name = "allow"
            reward = -0.25
        else:
            if selected_action != 0:
                self.remaining_budget -= 1
                self.budget_used += 1
                intervention_used = True

            if action_name == "allow":
                reward = (-1.0 - loss_scale) if is_fraud else (
                    0.03 if user_id in self.verified_accounts else 0.0
                )
            elif action_name == "review":
                reward = (1.35 + loss_scale - 0.15) if is_fraud else -0.48
                if is_fraud:
                    self.held_accounts.add(user_id)
            elif action_name == "step_up":
                outcome = _stable_fraction(txn_id, self.seed_value)
                if is_fraud:
                    intercepted = outcome < FRAUD_STEP_UP_SUCCESS_RATE
                    reward = (
                        0.95 + 0.8 * loss_scale
                        if intercepted else -0.55 - 0.5 * loss_scale
                    )
                    if intercepted:
                        self.mitigated_accounts.add(user_id)
                else:
                    verified = outcome < LEGIT_STEP_UP_VERIFICATION_RATE
                    reward = -0.16 if verified else -0.6
                    if verified:
                        self.verified_accounts.add(user_id)
            else:  # hold
                reward = (1.5 + loss_scale - 0.3) if is_fraud else -1.25
                self.held_accounts.add(user_id)

        self.action_counts[action_name] += 1
        self.total_reward += float(reward)
        self.position += 1
        terminated = self.position >= len(self.rows)
        truncated = False
        info = {
            "txn_id": txn_id,
            "action": action_name,
            "action_index": selected_action,
            "requested_action_index": requested_action,
            "learning_action_index": 3 if automatic_control else requested_action,
            "intervention_used": intervention_used,
            "automatic_control": automatic_control,
            "account_held": user_id in self.held_accounts,
            "account_mitigated": user_id in self.mitigated_accounts,
            "account_verified": user_id in self.verified_accounts,
            "budget_used": self.budget_used,
            "remaining_budget": self.remaining_budget,
            "invalid_intervention": invalid_intervention,
            "reward": float(reward),
        }
        return self._observation(), float(reward), terminated, truncated, info


def _tabular_state(row, graph_score, remaining_budget, budget, position,
                   queue_size, account_status=(0.0, 0.0, 0.0)):
    score = min(0.999999, max(0.0, float(graph_score)))
    risk_bin = min(4, int(score * 5))
    component = max(0, int(row.get("network_component_size", 0)))
    component_bin = 0 if component <= 1 else 1 if component == 2 else 2 if component <= 4 else 3
    pass_through = max(0.0, float(row.get("pass_through_ratio", 0.0)))
    flow_bin = 0 if pass_through < 0.25 else 1 if pass_through < 0.7 else 2
    amount_ratio = max(0.0, float(row.get("amount_ratio", 1.0)))
    amount_bin = 0 if amount_ratio < 1.5 else 1 if amount_ratio < 3 else 2
    velocity = max(0, int(row.get("velocity_1h", 0)))
    velocity_bin = 0 if velocity <= 1 else 1 if velocity <= 3 else 2
    budget_bin = min(4, int(remaining_budget / max(1, budget) * 4))
    queue_bin = min(3, int(position / max(1, queue_size) * 4))
    return (
        risk_bin, component_bin, flow_bin, amount_bin, velocity_bin,
        budget_bin, queue_bin, *tuple(int(value) for value in account_status),
    )


def _run_tabular_policy(env, rows, graph_scores, q_values, training, rng, epsilon=0.0):
    observation, _ = env.reset()
    total_reward = 0.0
    action_rows = []
    done = False
    while not done:
        position = env.position
        key = _tabular_state(
            rows[position],
            graph_scores[position],
            env.remaining_budget,
            env.budget,
            position,
            len(rows),
            env._account_status(rows[position].get("user_id")),
        )
        if training and rng.random() < epsilon:
            action = rng.randrange(len(ACTION_NAMES))
        else:
            values = q_values[key]
            best = max(values)
            choices = [index for index, value in enumerate(values) if value == best]
            action = choices[0]
        next_observation, reward, terminated, truncated, info = env.step(action)
        next_position = env.position
        if training:
            if terminated or truncated:
                future = 0.0
            else:
                next_key = _tabular_state(
                    rows[next_position],
                    graph_scores[next_position],
                    env.remaining_budget,
                    env.budget,
                    next_position,
                    len(rows),
                    env._account_status(rows[next_position].get("user_id")),
                )
                future = max(q_values[next_key])
            requested_action = info["learning_action_index"]
            old = q_values[key][requested_action]
            q_values[key][requested_action] = old + 0.12 * (
                reward + 0.95 * future - old
            )
        action_rows.append((
            info["txn_id"], info["action"], info["intervention_used"]
        ))
        total_reward += reward
        observation = next_observation
        done = terminated or truncated
    return total_reward, action_rows


def _train_tabular_q(rows, labels, states, graph_scores, budget, episodes, seed):
    env = InvestigationBudgetEnv(rows, labels, states, budget, seed=seed)
    q_values = defaultdict(lambda: [0.0] * len(ACTION_NAMES))
    rng = random.Random(seed)
    epsilon = 1.0
    for episode in range(episodes):
        _run_tabular_policy(
            env, rows, graph_scores, q_values, True, rng, epsilon=epsilon
        )
        epsilon = max(0.05, epsilon * 0.96)
    return q_values


def _make_dqn(torch, input_dim):
    from torch import nn

    class QNetwork(nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = nn.Sequential(
                nn.Linear(input_dim, 128),
                nn.ReLU(),
                nn.Linear(128, 64),
                nn.ReLU(),
                nn.Linear(64, len(ACTION_NAMES)),
            )

        def forward(self, x):
            return self.layers(x)

    return QNetwork()


def _train_dqn(rows, labels, states, budget, episodes, seed):
    torch = __import__("torch")
    train_env = InvestigationBudgetEnv(rows, labels, states, budget, seed=seed)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    online = _make_dqn(torch, train_env.observation_space.shape[0])
    target = _make_dqn(torch, train_env.observation_space.shape[0])
    target.load_state_dict(online.state_dict())
    optimizer = torch.optim.Adam(online.parameters(), lr=0.001)
    loss_function = torch.nn.SmoothL1Loss()
    replay = deque(maxlen=20_000)
    batch_size = 32
    global_step = 0
    update_step = 0
    epsilon = 1.0
    gamma = 0.95

    online.train()
    for episode in range(episodes):
        observation, _ = train_env.reset(seed=seed + episode)
        done = False
        while not done:
            if rng.random() < epsilon:
                action = int(rng.integers(0, len(ACTION_NAMES)))
            else:
                with torch.no_grad():
                    values = online(torch.tensor(observation, dtype=torch.float32).unsqueeze(0))
                    action = int(values.argmax(dim=1).item())

            next_observation, reward, terminated, truncated, info = train_env.step(action)
            done = terminated or truncated
            replay.append((
                observation.copy(),
                info["learning_action_index"],
                float(reward),
                next_observation.copy(),
                float(done),
            ))
            observation = next_observation
            global_step += 1

            if len(replay) >= batch_size and global_step % 16 == 0:
                batch = [replay[index] for index in rng.choice(len(replay), batch_size, replace=False)]
                states_batch = torch.tensor(
                    np.asarray([item[0] for item in batch]), dtype=torch.float32
                )
                actions_batch = torch.tensor(
                    [item[1] for item in batch], dtype=torch.long
                ).unsqueeze(1)
                rewards_batch = torch.tensor(
                    [item[2] for item in batch], dtype=torch.float32
                )
                next_batch = torch.tensor(
                    np.asarray([item[3] for item in batch]), dtype=torch.float32
                )
                done_batch = torch.tensor(
                    [item[4] for item in batch], dtype=torch.float32
                )

                current = online(states_batch).gather(1, actions_batch).squeeze(1)
                with torch.no_grad():
                    future = target(next_batch).max(dim=1).values
                    expected = rewards_batch + gamma * (1.0 - done_batch) * future
                loss = loss_function(current, expected)
                optimizer.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(online.parameters(), 5.0)
                optimizer.step()
                update_step += 1
                if update_step % 100 == 0:
                    target.load_state_dict(online.state_dict())

        epsilon = max(0.05, epsilon * 0.9)

    online.eval()
    return online


def _run_dqn_policy(env, model):
    torch = __import__("torch")
    observation, _ = env.reset()
    action_rows = []
    total_reward = 0.0
    done = False
    with torch.no_grad():
        while not done:
            position = env.position
            values = model(torch.tensor(observation, dtype=torch.float32).unsqueeze(0))
            action = int(values.argmax(dim=1).item())
            next_observation, reward, terminated, truncated, info = env.step(action)
            action_rows.append((
                info["txn_id"], info["action"], info["intervention_used"]
            ))
            total_reward += reward
            observation = next_observation
            done = terminated or truncated
    return total_reward, action_rows


def _action_summary(action_rows):
    counts = {name: 0 for name in ACTION_NAMES}
    for row in action_rows:
        action = row[1]
        counts[action] += 1
    return counts


def run_rl_experiment(
    events,
    labels,
    seed=19,
    graph_share=0.4,
    train_share=0.5,
    budget_fraction=0.05,
    gnn_epochs=30,
    hidden_channels=24,
    q_episodes=30,
    dqn_episodes=8,
):
    """Train tabular Q-learning and DQN policies over a constrained review queue.

    A frozen R-GCN trained on the middle window supplies graph embeddings. The
    RL agents see those embeddings, point-in-time transaction features and
    remaining budget/queue context. Training labels are available only through
    the simulator's reward function; holdout labels are used for final metrics.
    """
    try:
        torch = __import__("torch")
    except ImportError as exc:
        raise RuntimeError('RL requires PyTorch. Install ".[rl]".') from exc
    del torch

    transaction_ids = _event_transaction_ids(events)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if (
        isinstance(budget_fraction, bool)
        or not isinstance(budget_fraction, (float, int))
        or not math.isfinite(budget_fraction)
        or not 0 < budget_fraction <= 1
    ):
        raise ValueError("budget_fraction must be a finite number in (0, 1]")
    for value, name in (
        (gnn_epochs, "gnn_epochs"),
        (hidden_channels, "hidden_channels"),
        (q_episodes, "q_episodes"),
        (dqn_episodes, "dqn_episodes"),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if gnn_epochs > 500 or q_episodes > 500 or dqn_episodes > 100:
        raise ValueError("Requested training duration exceeds the safety limit")

    rows = build_features(events)
    if {row["txn_id"] for row in rows} != transaction_ids:
        raise ValueError("Feature rows must map one-to-one to input transactions")
    graph_rows, train_rows, test_rows, graph_cutoff, train_cutoff = _temporal_partitions(
        rows, graph_share, train_share
    )
    graph = build_temporal_hetero_graph(events, graph_cutoff)
    if not graph.account_to_index:
        raise ValueError("The graph history must contain account nodes")

    all_labels = _label_map(labels, transaction_ids)
    train_labels = {
        txn_id: scenario
        for txn_id, scenario in all_labels.items()
        if txn_id in {row["txn_id"] for row in train_rows}
    }
    test_labels = {
        txn_id: scenario
        for txn_id, scenario in all_labels.items()
        if txn_id in {row["txn_id"] for row in test_rows}
    }
    train_y = [int(row["txn_id"] in train_labels) for row in train_rows]
    if not any(train_y) or all(train_y):
        raise ValueError("The RL training window must contain fraud and legitimate transactions")

    graph_model = _fit_graph_model(
        graph,
        train_rows,
        test_rows,
        train_y,
        _matrix(test_rows),
        "rgcn",
        seed,
        gnn_epochs,
        hidden_channels,
        return_details=True,
    )
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    train_matrix = scaler.fit_transform(_matrix(train_rows))
    test_matrix = scaler.transform(_matrix(test_rows))
    train_states = np.concatenate((
        np.asarray(graph_model["train_account_embeddings"], dtype=np.float32),
        train_matrix.astype(np.float32),
        np.asarray(graph_model["train_risk_scores"], dtype=np.float32).reshape(-1, 1),
    ), axis=1)
    test_states = np.concatenate((
        np.asarray(graph_model["test_account_embeddings"], dtype=np.float32),
        test_matrix.astype(np.float32),
        np.asarray(graph_model["test_risk_scores"], dtype=np.float32).reshape(-1, 1),
    ), axis=1)
    if not np.isfinite(train_states).all() or not np.isfinite(test_states).all():
        raise ValueError("RL state representations must contain only finite values")

    train_budget = max(1, min(len(train_rows), math.ceil(len(train_rows) * budget_fraction)))
    test_budget = max(1, min(len(test_rows), math.ceil(len(test_rows) * budget_fraction)))
    q_values = _train_tabular_q(
        train_rows,
        train_labels,
        train_states,
        graph_model["train_risk_scores"],
        train_budget,
        q_episodes,
        seed,
    )
    q_eval_env = InvestigationBudgetEnv(
        test_rows, test_labels, test_states, test_budget, seed=seed + 1
    )
    q_reward, q_actions = _run_tabular_policy(
        q_eval_env,
        test_rows,
        graph_model["test_risk_scores"],
        q_values,
        False,
        random.Random(seed + 1),
    )

    dqn = _train_dqn(
        train_rows,
        train_labels,
        train_states,
        train_budget,
        dqn_episodes,
        seed,
    )
    dqn_eval_env = InvestigationBudgetEnv(
        test_rows, test_labels, test_states, test_budget, seed=seed + 1
    )
    dqn_reward, dqn_actions = _run_dqn_policy(dqn_eval_env, dqn)

    gnn_top_k = sorted(
        (
            (row["txn_id"], float(score))
            for row, score in zip(test_rows, graph_model["test_risk_scores"])
        ),
        key=lambda item: (-item[1], item[0]),
    )[:test_budget]
    rules_ranked = []
    for row in test_rows:
        decision = apply_policy(score_transaction(row, version="v2"))
        if decision["decision"] in {"review", "hold", "block"}:
            rules_ranked.append((row["txn_id"], decision["score"]))
    rules_ranked.sort(key=lambda item: (-item[1], item[0]))

    def ranked_policy(action_rows):
        ranks = []
        for index, (txn_id, action, intervention_used) in enumerate(action_rows):
            if intervention_used:
                priority = {"step_up": 1.0, "review": 2.0, "hold": 3.0}[action]
                ranks.append((txn_id, priority + float(graph_model["test_risk_scores"][index]) * 1e-3))
        ranks.sort(key=lambda item: (-item[1], item[0]))
        return ranks

    q_ranked = ranked_policy(q_actions)
    dqn_ranked = ranked_policy(dqn_actions)
    metrics = {
        "tabular_q_learning": _capacity_metrics(
            q_ranked, test_labels, len(test_rows), test_budget
        ),
        "dqn": _capacity_metrics(
            dqn_ranked, test_labels, len(test_rows), test_budget
        ),
        "gnn_top_k_review": _capacity_metrics(
            gnn_top_k, test_labels, len(test_rows), test_budget
        ),
        "rules_v2": _capacity_metrics(
            rules_ranked, test_labels, len(test_rows), test_budget
        ),
    }

    def policy_detail(name, actions, reward, budget):
        counts = _action_summary(actions)
        spent = sum(bool(row[2]) for row in actions)
        automatic_controls = sum(
            row[1] != "allow" and not row[2] for row in actions
        )
        return {
            "total_simulated_reward": round(float(reward), 4),
            "budget": budget,
            "budget_used": spent,
            "automatic_account_controls": automatic_controls,
            "action_counts": counts,
            "metrics": metrics[name],
        }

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
            "node_counts": graph.node_counts,
            "edge_counts": graph.edge_counts,
            "labels_used": False,
            "strictly_pre_cutoff": True,
        },
        "training": {
            "transactions": len(train_rows),
            "fraud_transactions": sum(train_y),
            "legitimate_transactions": len(train_y) - sum(train_y),
            "q_learning_episodes": q_episodes,
            "dqn_episodes": dqn_episodes,
            "gnn_encoder": "R-GCN",
        },
        "test": {
            "transactions": len(test_rows),
            "fraud_transactions": len(test_labels),
        },
        "budget_fraction": budget_fraction,
        "action_space": list(ACTION_NAMES),
        "state_components": {
            "tabular_q_learning": [
                "discretized R-GCN risk score",
                "network component size",
                "pass-through ratio",
                "amount ratio",
                "transaction velocity",
                "remaining review budget",
                "queue position",
                "prior account hold state",
                "prior account mitigation state",
                "prior successful verification state",
            ],
            "dqn": [
                "R-GCN account embedding",
                "standardized point-in-time transaction features",
                "R-GCN transaction risk score",
                "remaining review budget",
                "queue progress",
                "prior account hold state",
                "prior account mitigation state",
                "prior successful verification state",
            ],
        },
        "labels_used_for_training": True,
        "evaluation_feedback": {
            "holdout_labels_in_observations": False,
            "holdout_labels_used_for_post_action_outcomes": True,
            "holdout_labels_used_for_policy_updates": False,
            "holdout_labels_used_for_retrospective_reward_and_metrics": True,
        },
        "intervention_assumptions": {
            "manual_review_is_oracle_adjudication": True,
            "fraud_step_up_success_rate": FRAUD_STEP_UP_SUCCESS_RATE,
            "legitimate_step_up_verification_rate": LEGIT_STEP_UP_VERIFICATION_RATE,
        },
        "policies": {
            "tabular_q_learning": policy_detail(
                "tabular_q_learning", q_actions, q_reward, test_budget
            ),
            "dqn": policy_detail("dqn", dqn_actions, dqn_reward, test_budget),
            "gnn_top_k_review": {
                "budget": test_budget,
                "budget_used": len(gnn_top_k),
                "metrics": metrics["gnn_top_k_review"],
            },
            "rules_v2": {
                "budget": test_budget,
                "budget_used": min(len(rules_ranked), test_budget),
                "metrics": metrics["rules_v2"],
            },
        },
    }
