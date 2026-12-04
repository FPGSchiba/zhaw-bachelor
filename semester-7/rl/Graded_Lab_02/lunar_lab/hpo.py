"""Hyperparameter optimisation with Optuna (TPE sampler + median pruning), generic over the agent class.

The search space stays algorithm-specific: pass a `suggest_config(trial) -> config` function.
"""

import warnings
from pathlib import Path
from typing import Callable

import matplotlib.pyplot as plt
import numpy as np
import optuna
import pandas as pd
from optuna.trial import FrozenTrial, TrialState
from optuna.visualization.matplotlib import plot_optimization_history, plot_param_importances

from lunar_lab.agent import Agent
from lunar_lab.evaluation import run_eval_episodes
from lunar_lab.runs import RUNS_DIR
from lunar_lab.training import ReportFn, train

HIDDEN_UNITS_LOG2_RANGE = (4, 8)  # units per hidden layer: 2**4 = 16 ... 2**8 = 256
UNITS_PARAM_PREFIX = "log2_units_"
FINISHED_STATES = (TrialState.COMPLETE, TrialState.PRUNED)

SuggestConfigFn = Callable[[optuna.Trial], dict]


def suggest_hidden_sizes(trial: optuna.Trial, n_layers: int = 2) -> list[int]:
    """Sample each hidden layer as a power of two, so TPE can learn ordinal trends like "wider is better"."""
    return [2 ** trial.suggest_int(f"{UNITS_PARAM_PREFIX}{layer}", *HIDDEN_UNITS_LOG2_RANGE)
            for layer in range(1, n_layers + 1)]


def decode_params(params: dict) -> dict:
    """Turn sampled trial parameters into config entries (log2_units_* -> hidden_sizes)."""
    unit_keys = sorted((key for key in params if key.startswith(UNITS_PARAM_PREFIX)),
                       key=lambda key: int(key.removeprefix(UNITS_PARAM_PREFIX)))
    decoded = {key: value for key, value in params.items() if not key.startswith(UNITS_PARAM_PREFIX)}
    if unit_keys:
        decoded["hidden_sizes"] = [2 ** params[key] for key in unit_keys]
    return decoded


def make_pruning_report(trial: optuna.Trial) -> ReportFn:
    """Return a train() report callback that feeds Optuna and stops the trial when it should be pruned."""
    def report(step: int, mean_reward: float) -> None:
        if np.isnan(mean_reward):  # no episode finished yet
            return
        trial.report(mean_reward, step)
        if trial.should_prune():
            raise optuna.TrialPruned(f"pruned at {step} transitions (mean reward {mean_reward:.1f})")
    return report


def make_objective(agent_cls: type[Agent], suggest_config: SuggestConfigFn, total_timesteps: int,
                   eval_episodes: int, eval_seed: int, n_trials_target: int) -> Callable[[optuna.Trial], float]:
    """Objective: train one sampled config for total_timesteps and return its mean greedy evaluation reward."""
    def objective(trial: optuna.Trial) -> float:
        config = {**suggest_config(trial), "total_timesteps": total_timesteps, "trial_number": trial.number}
        # trial.number also counts failed/older trials in the database, so label by trials actually finished
        n_finished = len(trial.study.get_trials(deepcopy=False, states=FINISHED_STATES))
        label = f"Trial #{trial.number} ({n_finished + 1}/{n_trials_target})"
        agent, _ = train(agent_cls, config, report=make_pruning_report(trial), progress_desc=f"{label} train")
        eval_rewards = run_eval_episodes(agent, eval_episodes, eval_seed, progress_desc=f"{label} eval ")
        mean_eval_reward = float(np.mean(eval_rewards))
        print(f"Trial {trial.number}: mean greedy evaluation reward = {mean_eval_reward:.2f}")
        return mean_eval_reward
    return objective


def create_study(study_name: str, seed: int, startup_trials: int = 15, pruner_startup_trials: int = 10,
                 pruner_warmup_steps: int = 100_000, runs_dir: Path = RUNS_DIR) -> optuna.Study:
    """Create or resume a study stored in runs_dir/<study_name>.db (resumable after a crash)."""
    runs_dir.mkdir(parents=True, exist_ok=True)  # SQLite cannot create its file in a missing folder
    return optuna.create_study(
        study_name=study_name,
        storage=f"sqlite:///{runs_dir / (study_name + '.db')}",
        load_if_exists=True,
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=seed, n_startup_trials=startup_trials),
        pruner=optuna.pruners.MedianPruner(n_startup_trials=pruner_startup_trials,
                                           n_warmup_steps=pruner_warmup_steps),
    )


def run_study(study: optuna.Study, objective: Callable[[optuna.Trial], float], n_trials: int,
              enabled: bool = True) -> None:
    """Run only the trials still missing to reach n_trials (crashed trials don't count as done)."""
    finished = len(study.get_trials(states=FINISHED_STATES))
    remaining = max(n_trials - finished, 0)
    print(f"{finished}/{n_trials} trials done, {'running' if enabled else 'would run'} {remaining} more")
    if enabled and remaining:
        study.optimize(objective, n_trials=remaining, gc_after_trial=True)


def top_trials(study: optuna.Study, k: int) -> list[FrozenTrial]:
    """The k best completed trials, best first."""
    completed = study.get_trials(states=(TrialState.COMPLETE,))
    return sorted(completed, key=lambda trial: trial.value, reverse=True)[:k]


def config_from_trial(trial: FrozenTrial, base_config: dict, total_timesteps: int) -> dict:
    """Turn a finished trial back into a full training config with a new budget."""
    return {
        **base_config,
        **decode_params(trial.params),
        "total_timesteps": total_timesteps,
        "hpo_trial": trial.number,
        "hpo_value": trial.value,
    }


def summarize_study(study: optuna.Study, k: int = 5) -> pd.DataFrame:
    """Print the best trial, plot history and parameter importances; returns the top-k completed trials."""
    states = [trial.state for trial in study.trials]
    print(f"{len(study.trials)} trials: {states.count(TrialState.COMPLETE)} complete, "
          f"{states.count(TrialState.PRUNED)} pruned")
    print(f"Best trial #{study.best_trial.number}: {study.best_value:.2f}")
    for name, value in study.best_params.items():
        print(f"  {name}: {value}")

    with warnings.catch_warnings():  # the matplotlib plots are flagged "experimental" by Optuna
        warnings.simplefilter("ignore", optuna.exceptions.ExperimentalWarning)
        plot_optimization_history(study)
        plt.show()
        plot_param_importances(study)
        plt.show()

    table = study.trials_dataframe(attrs=("number", "value", "state", "params"))
    return table[table["state"] == "COMPLETE"].sort_values("value", ascending=False).head(k)
