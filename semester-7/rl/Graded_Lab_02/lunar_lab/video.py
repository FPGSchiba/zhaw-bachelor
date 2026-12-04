"""Recording an mp4 of one greedy episode."""

from pathlib import Path

import gymnasium as gym
from gymnasium.wrappers import RecordVideo

from lunar_lab.agent import Agent
from lunar_lab.env import ENV_ID


def record_video(agent: Agent, video_dir: str | Path, seed: int = 7,
                 name_prefix: str = "lunarlander") -> tuple[Path, float]:
    """Play one greedy episode, save it as an mp4 in video_dir; returns (video path, total reward)."""
    video_env = RecordVideo(
        gym.make(ENV_ID, render_mode="rgb_array"),  # rgb_array = render frames off-screen
        video_folder=str(video_dir),
        episode_trigger=lambda episode_id: True,    # record every episode (we only play one)
        name_prefix=name_prefix,
        disable_logger=True,
    )
    state, _ = video_env.reset(seed=seed)
    total_reward = 0.0
    done = False
    while not done:
        # agents expect a batch (N, state_dim): add a batch axis, then take the single action back out
        action = agent.select_action(state[None])[0]
        state, reward, terminated, truncated, _ = video_env.step(action)
        total_reward += float(reward)
        done = terminated or truncated
    video_env.close()  # writes the mp4 to disk
    return Path(video_env.video_recorder.path), total_reward
