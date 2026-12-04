"""Saving and loading training runs.

A run folder holds ``model.pt`` (network weights), ``config.json`` (all hyperparameters),
one ``<curve>.npy`` per training curve and, once evaluated, ``eval_rewards.npy``.
"""

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from torch import nn

RUNS_DIR = Path("runs")
EVAL_REWARDS_FILE = "eval_rewards.npy"


def save_run(model_type: str, model: nn.Module, config: dict, curves: dict[str, list],
             runs_dir: Path = RUNS_DIR) -> Path:
    """Save weights, config and training curves into a new timestamped run folder."""
    run_dir = Path(runs_dir) / f"{model_type}_lunarlander_{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True, exist_ok=False)  # never overwrite an existing run
    torch.save(model.state_dict(), run_dir / "model.pt")
    (run_dir / "config.json").write_text(json.dumps(config, indent=2))
    for name, values in curves.items():
        np.save(run_dir / f"{name}.npy", np.asarray(values))
    print(f"Saved run to {run_dir}")
    return run_dir


def load_run_data(run_dir: str | Path) -> tuple[dict, dict[str, np.ndarray]]:
    """Return (config, training curves) of a saved run; older runs may lack some curves."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Run folder not found: {run_dir}")
    config = json.loads((run_dir / "config.json").read_text())
    curves = {
        path.stem: np.load(path)
        for path in sorted(run_dir.glob("*.npy"))
        if path.name != EVAL_REWARDS_FILE
    }
    return config, curves


def load_weights(run_dir: str | Path, model: nn.Module, device: torch.device) -> None:
    """Load a run's saved weights into a model of the same architecture."""
    state_dict = torch.load(Path(run_dir) / "model.pt", map_location=device)
    model.load_state_dict(state_dict)


def save_eval_rewards(run_dir: str | Path, eval_rewards: np.ndarray) -> Path:
    """Store raw evaluation rewards in the run folder (overwrites a previous evaluation)."""
    path = Path(run_dir) / EVAL_REWARDS_FILE
    np.save(path, eval_rewards)
    return path


def find_runs(prefix: str, runs_dir: Path = RUNS_DIR) -> list[Path]:
    """Return all run folders whose name starts with prefix, oldest first."""
    return sorted(path for path in Path(runs_dir).glob(f"{prefix}*") if path.is_dir())
