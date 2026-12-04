"""Shared infrastructure for the LunarLander labs.

Algorithms subclass `Agent` (agent.py) and `Buffer` (buffers.py); everything else (training loop, evaluation, runs, plots,
video, hyperparameter optimisation) works with any such agent.
"""

from lunar_lab.agent import Agent
from lunar_lab.buffers import Buffer, Field
from lunar_lab.env import ENV_ID, SOLVED_THRESHOLD, env_dims, get_device, make_env
from lunar_lab.evaluation import EVAL_EPISODES, EVAL_SEED, evaluate_agent_run, run_eval_episodes
from lunar_lab.plotting import (
    moving_average,
    plot_learning_curve,
    plot_seed_robustness,
    smoothed_curve_on_grid,
)
from lunar_lab.runs import (
    RUNS_DIR,
    find_runs,
    load_run_data,
    load_weights,
    save_eval_rewards,
    save_run,
)
from lunar_lab.schedules import linear_epsilon
from lunar_lab.training import train
from lunar_lab.video import record_video

__all__ = [
    "Agent",
    "Buffer",
    "Field",
    "ENV_ID",
    "SOLVED_THRESHOLD",
    "env_dims",
    "get_device",
    "make_env",
    "EVAL_EPISODES",
    "EVAL_SEED",
    "evaluate_agent_run",
    "run_eval_episodes",
    "moving_average",
    "plot_learning_curve",
    "plot_seed_robustness",
    "smoothed_curve_on_grid",
    "RUNS_DIR",
    "find_runs",
    "load_run_data",
    "load_weights",
    "save_eval_rewards",
    "save_run",
    "linear_epsilon",
    "train",
    "record_video",
]
# Optuna helpers live in `lunar_lab.hpo` (imported explicitly, so optuna stays an optional dependency).
