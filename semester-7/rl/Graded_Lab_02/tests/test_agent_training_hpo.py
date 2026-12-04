"""Tests for the Agent base class, the generic training loop, schedules and the Optuna helpers."""

from pathlib import Path

import numpy as np
import optuna
import pytest
import torch
from torch import nn

from lunar_lab import Agent, linear_epsilon, run_eval_episodes, train
from lunar_lab.hpo import (
    config_from_trial,
    create_study,
    decode_params,
    make_objective,
    make_pruning_report,
    run_study,
    suggest_hidden_sizes,
    summarize_study,
    top_trials,
)

CPU = torch.device("cpu")


class LinearAgent(Agent):
    """Minimal agent: a linear policy that never learns, but records how the loop calls it."""

    def __init__(self, config: dict, device: torch.device | None = None):
        super().__init__(config, device)
        self.model = nn.Linear(config["state_dim"], config["n_actions"])
        self.observed_steps: list[int] = []
        self.loaded = False

    @property
    def network(self) -> nn.Module:
        return self.model

    def select_action(self, states: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            return self.model(torch.as_tensor(states, dtype=torch.float32)).argmax(dim=1).numpy()

    def act(self, states: np.ndarray, step: int) -> np.ndarray:
        return self.rng.integers(0, self.config["n_actions"], size=len(states))

    def observe(self, states, actions, rewards, next_states, dones, infos, step) -> list[float]:
        assert next_states.shape == states.shape
        for i, done in enumerate(dones):  # finished envs must get their true final state, not the reset one
            if done:
                np.testing.assert_allclose(next_states[i], infos[i]["terminal_observation"])
        self.observed_steps.append(step)
        return [0.5]

    def progress_info(self) -> dict[str, float]:
        return {"steps": float(len(self.observed_steps))}

    def on_loaded(self) -> None:
        self.loaded = True


BASE_CONFIG = {"n_envs": 4, "seed": 0}


@pytest.mark.unit
class TestLinearEpsilon:
    def test_starts_at_eps_start(self):
        assert linear_epsilon(0, 1000, 1.0, 0.05, 0.1) == 1.0

    def test_halfway_through_decay(self):
        assert linear_epsilon(50, 1000, 1.0, 0.0, 0.1) == pytest.approx(0.5)

    def test_stays_at_eps_end_after_decay(self):
        assert linear_epsilon(100, 1000, 1.0, 0.05, 0.1) == 0.05
        assert linear_epsilon(900, 1000, 1.0, 0.05, 0.1) == 0.05


@pytest.mark.integration
class TestTrain:
    def test_counts_transitions_and_fills_config(self):
        agent, curves = train(LinearAgent, BASE_CONFIG, total_timesteps=400, device=CPU)
        assert agent.config["state_dim"] == 8 and agent.config["n_actions"] == 4
        assert agent.config["total_timesteps"] == 400
        assert agent.observed_steps == list(range(4, 401, 4))  # step = transitions after each env step
        assert curves["losses"] == [0.5] * 100

    def test_logs_finished_episodes(self):
        _, curves = train(LinearAgent, BASE_CONFIG, total_timesteps=2_000, device=CPU)
        n = len(curves["episode_rewards"])
        assert n > 0
        assert len(curves["episode_end_steps"]) == len(curves["episode_length"]) == n
        assert curves["episode_end_steps"] == sorted(curves["episode_end_steps"])

    def test_report_called_every_log_interval(self):
        calls: list[tuple[int, float]] = []
        train(LinearAgent, BASE_CONFIG, total_timesteps=2_000, log_interval=500, device=CPU,
              report=lambda step, mean: calls.append((step, mean)))
        assert [step for step, _ in calls] == [500, 1000, 1500, 2000]

    def test_report_exception_stops_training(self):
        def stop(step: int, mean: float) -> None:
            raise RuntimeError("stop")
        with pytest.raises(RuntimeError):
            train(LinearAgent, BASE_CONFIG, total_timesteps=2_000, log_interval=100, report=stop, device=CPU)

    def test_uses_total_timesteps_from_config_by_default(self):
        agent, _ = train(LinearAgent, {**BASE_CONFIG, "total_timesteps": 80}, device=CPU)
        assert agent.observed_steps[-1] == 80

    def test_verbose_prints_progress(self, capsys: pytest.CaptureFixture):
        train(LinearAgent, BASE_CONFIG, total_timesteps=200, log_interval=100, verbose=True, device=CPU)
        assert "Step 100" in capsys.readouterr().out


@pytest.mark.unit
class TestAgentSaveLoad:
    def test_load_restores_weights_and_calls_hook(self, tmp_path: Path):
        agent = LinearAgent({**BASE_CONFIG, "state_dim": 8, "n_actions": 4}, CPU)
        run_dir = agent.save("linear", {"episode_rewards": [1.0]}, runs_dir=tmp_path)

        loaded = LinearAgent.load(run_dir, CPU)
        assert isinstance(loaded, LinearAgent)
        assert loaded.loaded
        assert torch.equal(loaded.model.weight, agent.model.weight)

    def test_same_seed_gives_same_initial_network(self):
        config = {**BASE_CONFIG, "state_dim": 8, "n_actions": 4}
        assert torch.equal(LinearAgent(config, CPU).model.weight, LinearAgent(config, CPU).model.weight)

    def test_loaded_agent_can_be_evaluated(self, tmp_path: Path):
        agent = LinearAgent({**BASE_CONFIG, "state_dim": 8, "n_actions": 4}, CPU)
        loaded = LinearAgent.load(agent.save("linear", {}, runs_dir=tmp_path), CPU)
        assert run_eval_episodes(loaded, n_episodes=2, seed=0).shape == (2,)


@pytest.mark.unit
class TestHpoHelpers:
    def test_decode_params_builds_hidden_sizes_in_layer_order(self):
        params = {"lr": 1e-3, "log2_units_2": 8, "log2_units_1": 4}
        assert decode_params(params) == {"lr": 1e-3, "hidden_sizes": [16, 256]}

    def test_decode_params_without_units(self):
        assert decode_params({"lr": 1e-3}) == {"lr": 1e-3}

    def test_suggest_hidden_sizes_powers_of_two(self):
        trial = optuna.create_study().ask()
        sizes = suggest_hidden_sizes(trial, n_layers=3)
        assert len(sizes) == 3 and all(16 <= size <= 256 and size & (size - 1) == 0 for size in sizes)

    def test_pruning_report_skips_nan_and_prunes(self):
        study = optuna.create_study(pruner=optuna.pruners.ThresholdPruner(lower=0.0))
        report = make_pruning_report(study.ask())
        report(100, float("nan"))  # ignored
        with pytest.raises(optuna.TrialPruned):
            report(200, -5.0)


@pytest.mark.integration
class TestStudy:
    def test_study_runs_resumes_and_summarises(self, tmp_path: Path):
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        def suggest(trial: optuna.Trial) -> dict:
            return {**BASE_CONFIG, "lr": trial.suggest_float("lr", 1e-4, 1e-3, log=True),
                    "hidden_sizes": suggest_hidden_sizes(trial)}

        objective = make_objective(LinearAgent, suggest, total_timesteps=200, eval_episodes=1, eval_seed=0,
                                   n_trials_target=2)
        study = create_study("test", seed=0, startup_trials=1, pruner_warmup_steps=0, runs_dir=tmp_path)
        run_study(study, objective, n_trials=2)
        assert (tmp_path / "test.db").exists()

        resumed = create_study("test", seed=0, runs_dir=tmp_path)
        run_study(resumed, objective, n_trials=2)  # already complete -> no new trials
        assert len(resumed.trials) == 2

        run_study(resumed, objective, n_trials=3, enabled=False)  # disabled -> still nothing runs
        assert len(resumed.trials) == 2

        best = top_trials(resumed, k=1)[0]
        config = config_from_trial(best, BASE_CONFIG, total_timesteps=1_000)
        assert config["total_timesteps"] == 1_000 and config["hpo_trial"] == best.number
        assert len(config["hidden_sizes"]) == 2 and "log2_units_1" not in config

        table = summarize_study(resumed, k=5)
        assert len(table) == 2
