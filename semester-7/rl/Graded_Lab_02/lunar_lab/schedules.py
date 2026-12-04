"""Exploration schedules."""


def linear_epsilon(current_step: int, total_timesteps: int, eps_start: float, eps_end: float,
                   decay_fraction: float) -> float:
    """Linearly decay epsilon from eps_start to eps_end over the first decay_fraction of total_timesteps."""
    decay_steps = int(total_timesteps * decay_fraction)
    if current_step >= decay_steps:
        return eps_end
    return eps_start + (eps_end - eps_start) * (current_step / decay_steps)
