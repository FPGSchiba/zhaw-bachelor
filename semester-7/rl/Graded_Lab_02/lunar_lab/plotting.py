"""Learning-curve plots shared by all algorithms."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from lunar_lab.env import SOLVED_THRESHOLD

SMOOTHING_WINDOWS = {20: "#2a78d6", 100: "#eb6834"}  # window size -> line colour (colour-blind safe pair)
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # fixed categorical order for compared runs
RAW_COLOR = "#b5b4ad"
TEXT_SECONDARY = "#52514e"
GRID_COLOR = "#e6e5e0"


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    """Mean over each full window of consecutive values (length: len(values) - window + 1)."""
    if window < 1:
        raise ValueError(f"window must be >= 1, got {window}")
    return np.convolve(values, np.ones(window) / window, mode="valid")


def _style_axes(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    """Apply the shared recessive grid, labels, solved line and legend."""
    ax.axhline(SOLVED_THRESHOLD, color=TEXT_SECONDARY, linestyle="--", linewidth=1.2,
               label=f"Solved ({SOLVED_THRESHOLD})")
    ax.set_title(title, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower right", frameon=False)


def plot_learning_curve(curves: dict[str, np.ndarray], run_dir: str | Path,
                        title: str = "Training reward per episode") -> None:
    """Plot episode rewards with moving averages over episodes; saves learning_curve.png into run_dir."""
    rewards = np.asarray(curves["episode_rewards"])
    episodes = np.arange(1, len(rewards) + 1)

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(episodes, rewards, color=RAW_COLOR, linewidth=0.6, label="Episode reward")
    for window, color in SMOOTHING_WINDOWS.items():
        if len(rewards) < window:  # too few episodes for this window (e.g. very short test runs)
            continue
        # each average belongs to the last episode of its window
        ax.plot(episodes[window - 1:], moving_average(rewards, window),
                color=color, linewidth=2, label=f"Moving average ({window} episodes)")
    ax.set_xlim(1, max(len(rewards), 2))
    _style_axes(ax, title, "Episode", "Episode reward")

    fig.tight_layout()
    fig.savefig(Path(run_dir) / "learning_curve.png", dpi=200)  # save before show, or the file is blank
    plt.show()


def smoothed_curve_on_grid(curves: dict[str, np.ndarray], grid: np.ndarray, window: int = 100) -> np.ndarray:
    """Moving average of a run's episode rewards, interpolated onto a common transitions grid."""
    rewards = np.asarray(curves["episode_rewards"])
    window = min(window, len(rewards))  # very short runs have fewer episodes than the window
    smoothed = moving_average(rewards, window)
    return np.interp(grid, np.asarray(curves["episode_end_steps"])[window - 1:], smoothed)


def plot_seed_robustness(groups: dict[str, list[dict[str, np.ndarray]]], grid: np.ndarray,
                         save_path: str | Path,
                         title: str = "Seed robustness: 100-episode moving average of training reward") -> None:
    """Plot the mean (line) and min/max (band) across seeds for each group of runs."""
    if len(groups) > len(SERIES_COLORS):
        raise ValueError(f"at most {len(SERIES_COLORS)} groups can be compared in one plot")
    fig, ax = plt.subplots(figsize=(12, 5))
    for (name, runs), color in zip(groups.items(), SERIES_COLORS):
        smoothed = np.array([smoothed_curve_on_grid(curves, grid) for curves in runs])
        ax.fill_between(grid, smoothed.min(axis=0), smoothed.max(axis=0), color=color, alpha=0.15, linewidth=0)
        label = f"{name}: mean of {len(runs)} seeds (band = min/max)" if len(runs) > 1 else f"{name}: 1 run"
        ax.plot(grid, smoothed.mean(axis=0), color=color, linewidth=2, label=label)
    _style_axes(ax, title, "Transitions", "Episode reward (MA 100)")
    fig.tight_layout()
    fig.savefig(save_path, dpi=200)
    plt.show()
