"""Greedy evaluation of any agent with a ``select_action`` method."""

from pathlib import Path

import numpy as np
from tqdm import tqdm

from lunar_lab.agent import Agent
from lunar_lab.env import make_env
from lunar_lab.runs import save_eval_rewards

EVAL_EPISODES = 10  # the lab asks for the mean over 10 evaluation episodes
EVAL_SEED = 123     # different from training, so the agent is tested on unseen start conditions


def run_eval_episodes(agent: Agent, n_episodes: int = EVAL_EPISODES, seed: int = EVAL_SEED,
                      progress_desc: str | None = None) -> np.ndarray:
    """Play n_episodes with the agent's greedy policy on a fresh environment; returns episode rewards.

    progress_desc: label for a tqdm progress bar over episodes; None disables the bar.
    """
    if n_episodes < 1:
        raise ValueError(f"n_episodes must be >= 1, got {n_episodes}")
    eval_env = make_env(n_envs=1, seed=seed)
    states = eval_env.reset()
    episode_rewards: list[float] = []
    with tqdm(total=n_episodes, desc=progress_desc, unit="ep", disable=progress_desc is None) as progress_bar:
        while len(episode_rewards) < n_episodes:
            actions = agent.select_action(states)  # greedy
            states, _, dones, infos = eval_env.step(actions)
            for done, info in zip(dones, infos):
                if done:
                    episode_rewards.append(info["episode"]["r"])
                    progress_bar.update(1)
                    progress_bar.set_postfix(last=f"{episode_rewards[-1]:.1f}",
                                             mean=f"{np.mean(episode_rewards):.1f}")
    eval_env.close()
    return np.asarray(episode_rewards)


def evaluate_agent_run(run_dir: str | Path, agent: Agent, n_episodes: int = EVAL_EPISODES,
                       seed: int = EVAL_SEED) -> np.ndarray:
    """Evaluate a loaded agent, print mean +/- std and save the raw rewards into its run folder."""
    eval_rewards = run_eval_episodes(agent, n_episodes, seed)
    path = save_eval_rewards(run_dir, eval_rewards)
    print(f"{Path(run_dir).name}: {eval_rewards.mean():.2f} +/- {eval_rewards.std():.2f} "
          f"over {n_episodes} episodes (seed {seed}) -> {path}")
    return eval_rewards
