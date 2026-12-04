"""Tests for the shared lunar_lab package."""

import json
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pytest
import torch
from torch import nn

from lunar_lab import (
    EVAL_EPISODES,
    Agent,
    env_dims,
    evaluate_agent_run,
    find_runs,
    load_run_data,
    load_weights,
    make_env,
    moving_average,
    plot_learning_curve,
    plot_seed_robustness,
    record_video,
    run_eval_episodes,
    save_run,
    smoothed_curve_on_grid,
)


class ConstantAgent(Agent):
    """Always fires the same engine; deterministic stand-in for a trained agent."""

    def __init__(self, action: int = 0):
        super().__init__({"seed": 0}, torch.device("cpu"))
        self.action = action
        self.model = nn.Linear(8, 4)

    @property
    def network(self) -> nn.Module:
        return self.model

    def select_action(self, states: np.ndarray) -> np.ndarray:
        return np.full(len(states), self.action, dtype=np.int64)

    def act(self, states: np.ndarray, step: int) -> np.ndarray:
        return self.select_action(states)

    def observe(self, states, actions, rewards, next_states, dones, infos, step) -> list[float]:
        return []


def make_curves(n_episodes: int, total_transitions: int = 100_000) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(0)
    return {
        "episode_rewards": rng.normal(0, 100, n_episodes),
        "episode_end_steps": np.linspace(total_transitions / n_episodes, total_transitions, n_episodes),
    }


@pytest.mark.unit
class TestMovingAverage:
    def test_length_is_values_minus_window_plus_one(self):
        assert len(moving_average(np.arange(10.0), 3)) == 8

    def test_values_are_window_means(self):
        np.testing.assert_allclose(moving_average(np.array([1.0, 2.0, 3.0, 4.0]), 2), [1.5, 2.5, 3.5])

    def test_rejects_non_positive_window(self):
        with pytest.raises(ValueError):
            moving_average(np.arange(5.0), 0)


@pytest.mark.unit
class TestEnv:
    def test_dims_of_lunarlander(self):
        env = make_env(n_envs=2, seed=0)
        assert env_dims(env) == (8, 4)
        assert env.reset().shape == (2, 8)
        env.close()

    def test_rejects_zero_envs(self):
        with pytest.raises(ValueError):
            make_env(n_envs=0)


@pytest.mark.unit
class TestRuns:
    def test_save_and_load_round_trip(self, tmp_path: Path):
        model = nn.Linear(8, 4)
        config = {"lr": 1e-3, "hidden_sizes": [64, 64]}
        curves = {"episode_rewards": [1.0, 2.0], "losses": [0.5]}
        run_dir = save_run("test", model, config, curves, runs_dir=tmp_path)

        loaded_config, loaded_curves = load_run_data(run_dir)
        assert loaded_config == config
        assert set(loaded_curves) == {"episode_rewards", "losses"}
        np.testing.assert_allclose(loaded_curves["episode_rewards"], [1.0, 2.0])

        fresh = nn.Linear(8, 4)
        load_weights(run_dir, fresh, torch.device("cpu"))
        assert torch.equal(fresh.weight, model.weight)

    def test_eval_rewards_are_not_a_training_curve(self, tmp_path: Path):
        run_dir = save_run("test", nn.Linear(2, 2), {}, {"episode_rewards": [1.0]}, runs_dir=tmp_path)
        np.save(run_dir / "eval_rewards.npy", np.array([5.0]))
        _, curves = load_run_data(run_dir)
        assert "eval_rewards" not in curves

    def test_load_missing_run_raises(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError):
            load_run_data(tmp_path / "does-not-exist")

    def test_save_never_overwrites(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        class FrozenClock:
            @staticmethod
            def now() -> datetime:
                return datetime(2026, 1, 1, 12, 0, 0)

        monkeypatch.setattr("lunar_lab.runs.datetime", FrozenClock)  # same timestamp -> same folder name
        save_run("same", nn.Linear(2, 2), {}, {}, runs_dir=tmp_path)
        with pytest.raises(FileExistsError):
            save_run("same", nn.Linear(2, 2), {}, {}, runs_dir=tmp_path)

    def test_find_runs_filters_by_prefix_and_ignores_files(self, tmp_path: Path):
        (tmp_path / "dqn-a_1").mkdir()
        (tmp_path / "dqn-b_2").mkdir()
        (tmp_path / "ppo-a_3").mkdir()
        (tmp_path / "dqn-file.db").write_text("")
        assert [p.name for p in find_runs("dqn-", runs_dir=tmp_path)] == ["dqn-a_1", "dqn-b_2"]


@pytest.mark.integration
class TestEvaluation:
    def test_returns_one_reward_per_episode(self):
        rewards = run_eval_episodes(ConstantAgent(), n_episodes=3, seed=1)
        assert rewards.shape == (3,)

    def test_is_deterministic_for_a_seed(self):
        first = run_eval_episodes(ConstantAgent(), n_episodes=2, seed=5)
        second = run_eval_episodes(ConstantAgent(), n_episodes=2, seed=5)
        np.testing.assert_allclose(first, second)

    def test_rejects_zero_episodes(self):
        with pytest.raises(ValueError):
            run_eval_episodes(ConstantAgent(), n_episodes=0)

    def test_evaluate_agent_run_saves_raw_rewards(self, tmp_path: Path):
        rewards = evaluate_agent_run(tmp_path, ConstantAgent(), n_episodes=2, seed=3)
        np.testing.assert_allclose(np.load(tmp_path / "eval_rewards.npy"), rewards)

    def test_default_episode_count_matches_lab(self):
        assert EVAL_EPISODES == 10


@pytest.mark.unit
class TestPlotting:
    def test_learning_curve_is_saved(self, tmp_path: Path):
        plot_learning_curve(make_curves(300), tmp_path)
        assert (tmp_path / "learning_curve.png").stat().st_size > 0

    def test_learning_curve_handles_runs_shorter_than_window(self, tmp_path: Path):
        plot_learning_curve(make_curves(15), tmp_path)
        assert (tmp_path / "learning_curve.png").exists()

    def test_smoothed_curve_matches_grid_length(self):
        grid = np.arange(10_000, 100_001, 10_000)
        assert smoothed_curve_on_grid(make_curves(500), grid).shape == grid.shape

    def test_smoothed_curve_handles_short_runs(self):
        grid = np.array([5_000, 10_000])
        assert smoothed_curve_on_grid(make_curves(20, 10_000), grid).shape == (2,)

    def test_seed_robustness_is_saved(self, tmp_path: Path):
        groups = {"a": [make_curves(400), make_curves(450)], "b": [make_curves(380)]}
        path = tmp_path / "seeds.png"
        plot_seed_robustness(groups, np.arange(20_000, 100_001, 10_000), path)
        assert path.stat().st_size > 0

    def test_seed_robustness_labels_single_runs(self, tmp_path: Path):
        plot_seed_robustness({"one": [make_curves(300)]}, np.arange(20_000, 100_001, 10_000), tmp_path / "one.png")
        legend = [text.get_text() for text in plt.gca().get_legend().get_texts()]
        assert "one: 1 run" in legend

    def test_seed_robustness_rejects_too_many_groups(self, tmp_path: Path):
        groups = {str(i): [make_curves(200)] for i in range(5)}
        with pytest.raises(ValueError):
            plot_seed_robustness(groups, np.arange(20_000, 100_001, 10_000), tmp_path / "x.png")


@pytest.mark.integration
def test_record_video_writes_mp4(tmp_path: Path):
    path, total_reward = record_video(ConstantAgent(), tmp_path, seed=0, name_prefix="test")
    assert path.exists() and path.suffix == ".mp4"
    assert isinstance(total_reward, float)


def test_config_files_are_plain_json(tmp_path: Path):
    run_dir = save_run("json", nn.Linear(2, 2), {"hidden_sizes": [16, 256]}, {}, runs_dir=tmp_path)
    assert json.loads((run_dir / "config.json").read_text()) == {"hidden_sizes": [16, 256]}
