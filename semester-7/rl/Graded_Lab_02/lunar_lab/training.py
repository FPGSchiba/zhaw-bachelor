"""The generic training loop: it only talks to the Agent interface."""

from typing import Callable

import numpy as np
import torch
from tqdm import tqdm

from lunar_lab.agent import Agent
from lunar_lab.env import env_dims, make_env

ReportFn = Callable[[int, float], None]  # (transitions so far, mean reward of the last 100 episodes)


def train(agent_cls: type[Agent], config: dict, total_timesteps: int | None = None,
          report: ReportFn | None = None, verbose: bool = False, log_interval: int = 2_000,
          progress_desc: str | None = None, device: torch.device | None = None) -> tuple[Agent, dict[str, list]]:
    """Train a new agent of agent_cls with the given config; returns the agent and its training curves.

    total_timesteps: transitions to train for (default: config["total_timesteps"]).
    report: called every log_interval transitions, e.g. to feed an Optuna pruner (may raise to stop).
    progress_desc: label for a tqdm progress bar over transitions; None disables the bar.
    """
    total_timesteps = total_timesteps or config["total_timesteps"]
    env = make_env(config["n_envs"], config["seed"])
    state_dim, n_actions = env_dims(env)
    agent = agent_cls({**config, "state_dim": state_dim, "n_actions": n_actions,
                       "total_timesteps": total_timesteps}, device)

    curves: dict[str, list] = {"losses": [], "episode_rewards": [], "episode_end_steps": [], "episode_length": []}
    states = env.reset()
    transitions = 0
    last_log = 0
    try:
        # the bar closes (and stays visible) even when a pruned trial raises out of the loop
        with tqdm(total=total_timesteps, desc=progress_desc, unit="tr", unit_scale=True,
                  disable=progress_desc is None) as progress_bar:
            while transitions < total_timesteps:
                actions = agent.act(states, transitions)
                next_states, rewards, dones, infos = env.step(actions)
                transitions += env.num_envs
                progress_bar.update(env.num_envs)

                # finished envs were auto-reset: their true final state is in the info dict
                real_next_states = next_states.copy()
                for i, done in enumerate(dones):
                    if done:
                        real_next_states[i] = infos[i]["terminal_observation"]

                curves["losses"].extend(
                    agent.observe(states, actions, rewards, real_next_states, dones, infos, transitions))
                _log_finished_episodes(curves, infos, transitions)

                if transitions - last_log >= log_interval:
                    last_log = transitions
                    mean_reward_100 = _mean_last_100(curves["episode_rewards"])
                    info = {key: f"{value:.2f}" for key, value in agent.progress_info().items()}
                    progress_bar.set_postfix(mean_100=f"{mean_reward_100:.1f}", **info)
                    if report is not None:
                        report(transitions, mean_reward_100)
                    if verbose:
                        print(f"Step {transitions}: mean reward (last 100 episodes) = {mean_reward_100:.2f} {info}")

                states = next_states  # the auto-reset states, where the envs actually are now
    finally:
        env.close()
    return agent, curves


def _log_finished_episodes(curves: dict[str, list], infos: list[dict], transitions: int) -> None:
    """Append reward, end step and length of every episode that finished in this step."""
    for info in infos:
        if "episode" in info:
            curves["episode_rewards"].append(info["episode"]["r"])
            curves["episode_end_steps"].append(transitions)
            curves["episode_length"].append(info["episode"]["l"])


def _mean_last_100(episode_rewards: list[float]) -> float:
    """Mean of the last 100 episode rewards, NaN before the first episode finished."""
    return float(np.mean(episode_rewards[-100:])) if episode_rewards else float("nan")
