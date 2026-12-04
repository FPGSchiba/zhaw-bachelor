"""Environment and device helpers."""

import torch
from stable_baselines3.common.env_util import make_vec_env
from stable_baselines3.common.vec_env import VecEnv

ENV_ID = "LunarLander-v2"
SOLVED_THRESHOLD = 200  # an episode scoring >= 200 counts as a solution


def get_device() -> torch.device:
    """Return the Apple GPU (MPS) when available, otherwise the CPU."""
    return torch.device("mps" if torch.backends.mps.is_available() else "cpu")


def make_env(n_envs: int, seed: int | None = None) -> VecEnv:
    """Create a seeded, Monitor-wrapped vectorised LunarLander environment."""
    if n_envs < 1:
        raise ValueError(f"n_envs must be >= 1, got {n_envs}")
    return make_vec_env(ENV_ID, n_envs=n_envs, seed=seed)


def env_dims(env: VecEnv) -> tuple[int, int]:
    """Return (state_dim, n_actions) of a vectorised environment."""
    return env.observation_space.shape[0], int(env.action_space.n)
