"""Run the PPO hyperparameter study from a terminal instead of the notebook.

Inside an IDE notebook the streamed progress bars slow training down ~4x; a terminal renders them for free.
This script executes the notebook's own code cells (algorithm, config, HPO setup), then starts/resumes the study
stored in runs/ppo_lunarlander_hpo.db, so the notebook can show the results afterwards.

Usage (from this folder):
    caffeinate -i python run_ppo_hpo.py            # the real study
    python run_ppo_hpo.py --smoke                  # 2 tiny trials in a separate study, to test the pipeline
"""

import os
import sys

import matplotlib

sys.path.insert(0, os.getcwd())  # lunar_lab lives next to the notebook
matplotlib.use("Agg")            # no plot windows from the notebook cells

import nbformat  # noqa: E402

NOTEBOOK = "PPO_lands_on_the_moon.ipynb"
SMOKE_OVERRIDES = {
    "PPO_HPO_TIMESTEPS = TOTAL_TIMESTEPS": "PPO_HPO_TIMESTEPS = 24_000",
    "PPO_HPO_TRIALS = 50": "PPO_HPO_TRIALS = 2",
    "PPO_PRUNER_WARMUP = 400_000": "PPO_PRUNER_WARMUP = 0",
    "PPO_HPO_EVAL_EPISODES = 20": "PPO_HPO_EVAL_EPISODES = 2",
    '"ppo_lunarlander_hpo"': '"ppo_lunarlander_hpo_smoke"',
}


def main(smoke: bool) -> None:
    """Execute the notebook's definition and HPO setup cells, then run the study."""
    cells = [cell.source for cell in nbformat.read(NOTEBOOK, as_version=4).cells if cell.cell_type == "code"]
    config_index = next(i for i, source in enumerate(cells) if "PPO_CONFIG = {" in source)
    setup_index = next(i for i, source in enumerate(cells) if "def suggest_ppo_config" in source)
    setup = cells[setup_index]
    if smoke:
        for old, new in SMOKE_OVERRIDES.items():
            setup = setup.replace(old, new)

    namespace: dict = {"__name__": "__main__"}
    for source in [*cells[: config_index + 1], setup]:  # training flags in these cells stay False
        exec(compile(source, NOTEBOOK, "exec"), namespace)
    namespace["run_study"](namespace["ppo_study"], namespace["ppo_objective"], namespace["PPO_HPO_TRIALS"])


if __name__ == "__main__":
    main(smoke="--smoke" in sys.argv)
