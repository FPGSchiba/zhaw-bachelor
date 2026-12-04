"""Base class for all agents (DQN, PPO, ...).

Same idea as the Learner/Explorer interfaces of Graded Lab 1: the training loop, the evaluation,
the video and the HPO only talk to this interface, so any algorithm that implements it can use
all of the shared infrastructure.

The training loop calls, for every vectorised environment step:
  - act(states, step)       -> actions to take while training (with exploration)
  - observe(..., step)      -> learn from the step that just happened; returns the losses computed
Evaluation and video only call:
  - select_action(states)   -> greedy actions (the lab's required interface)
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Self

import numpy as np
import torch
from torch import nn

from lunar_lab.env import get_device
from lunar_lab.runs import RUNS_DIR, load_run_data, load_weights, save_run

DEFAULT_SEED = 42


class Agent(ABC):
    """Base class: stores the config and device, seeds torch, and saves/loads the agent's network."""

    def __init__(self, config: dict, device: torch.device | None = None):
        self.config = config
        self.device = device or get_device()
        self.seed = config.get("seed", DEFAULT_SEED)
        torch.manual_seed(self.seed)  # before subclasses create their networks -> reproducible init
        self.rng = np.random.default_rng(self.seed)

    @property
    @abstractmethod
    def network(self) -> nn.Module:
        """The module whose weights define the trained agent (saved to and loaded from model.pt)."""

    @abstractmethod
    def select_action(self, states: np.ndarray) -> np.ndarray:
        """Greedy actions for a batch of states (N, state_dim) -> (N,); used for evaluation."""

    @abstractmethod
    def act(self, states: np.ndarray, step: int) -> np.ndarray:
        """Actions to take during training at transition count `step` (may explore)."""

    @abstractmethod
    def observe(self, states: np.ndarray, actions: np.ndarray, rewards: np.ndarray,
                next_states: np.ndarray, dones: np.ndarray, infos: list[dict], step: int) -> list[float]:
        """Learn from one vectorised step; next_states hold the true final states of finished episodes.

        Returns the losses of all gradient steps done in this call (possibly none).
        """

    def progress_info(self) -> dict[str, float]:
        """Extra values shown on the training progress bar (e.g. epsilon). Default: none."""
        return {}

    def on_loaded(self) -> None:
        """Hook called after weights were loaded from disk. Default: nothing to do."""

    def save(self, model_type: str, curves: dict[str, list], runs_dir: Path = RUNS_DIR) -> Path:
        """Save network, config and training curves into a new run folder."""
        return save_run(model_type, self.network, self.config, curves, runs_dir=runs_dir)

    @classmethod
    def load(cls, run_dir: str | Path, device: torch.device | None = None) -> Self:
        """Rebuild a trained agent of this class from a run folder."""
        config, _ = load_run_data(run_dir)
        agent = cls(config, device)
        load_weights(run_dir, agent.network, agent.device)
        agent.on_loaded()
        return agent
