# Goal

Train a from-scratch DQN agent (exposing `agent.select_action(states)`) that solves
LunarLander-v2 — mean reward ≥ 200 over 10 evaluation episodes — and produce the
learning curves, evaluation score and video for the report. Then compare it against a
from-scratch PPO agent under the same budget and evaluation protocol.

## Success criteria
- [x] DQN implemented from scratch in PyTorch (Q-network, replay buffer, target network, ε-greedy)
- [x] Trained for 1,000,000 timesteps on the 16-env vectorized environment (MPS backend)
- [x] Learning curve (episode reward vs. episodes) plotted
- [x] Mean ± std reward over 10 evaluation episodes on a separate eval env (baseline 273.54 ± 24.55)
- [ ] Video of one episode of the trained agent, linked in the report (mp4 exists, upload + link missing)
- [x] HPO (Optuna, 70 trials) + re-validation of top 3 on 1M: baseline config still best
- [ ] Seed robustness: baseline vs. HPO #48, 3 seeds each
- [ ] PPO from scratch, same budget/eval, compared to DQN
- [ ] Report (≤3 pages + ≤1 page discussion) with hyperparameters and how they were chosen

## Team
Jann Erhardt, Gian Gamper (gampegia)

## Layout
- `DQN_lands_on_the_moon updated.ipynb`: original working notebook (development history, untouched)
- `DQN_lands_on_the_moon.ipynb`: clean DQN notebook (`DQNAgent(Agent)` in the notebook, everything else from `lunar_lab`)
- `PPO_lands_on_the_moon.ipynb`: PPO from scratch (`PPOAgent(Agent)`, `RolloutBuffer(Buffer)`, GAE) + DQN vs. PPO comparison
- `lunar_lab/`: shared code for DQN and PPO (tests in `tests/`, `python -m pytest`):
  `Agent` and `Buffer` base classes, generic `train` loop, `linear_epsilon`,
  evaluation, runs, plotting, video, Optuna helpers (`lunar_lab.hpo`)
- `runs/`: saved runs, HPO study, plots (git-ignored)

## Current focus
DQN seed robustness runs (4 × 1M) → review PPO notebook + DQN vs. PPO comparison → report

## Findings for the report
- HPO on 300k-transition snapshots favoured low γ (~0.983) and frequent target syncs; at 1M these
  configs converge to hovering policies (up to 49% of episodes hit the 1000-step limit).
- The RL-Zoo-based baseline remained best (273.5 vs. 256.9 for HPO #48) → truncated HPO objective ≠ final performance.

- PPO (64x64 nets, 64-sample mini-batches) trains ~3x faster on CPU than on MPS: transfer overhead dominates.
