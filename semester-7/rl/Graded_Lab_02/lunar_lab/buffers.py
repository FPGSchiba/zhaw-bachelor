"""Base class for experience buffers (DQN's replay buffer, PPO's rollout buffer, ...).

A buffer stores named per-step fields in preallocated numpy arrays, one row per transition.
Subclasses only decide WHERE new rows are written (`_write_indices`) and how rows are read out
(e.g. random sampling vs. shuffled epochs over everything).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Field:
    """Layout of one stored quantity.

    shape: per-row shape, e.g. (8,) for states, () for rewards.
    computed: filled in later by the algorithm (e.g. PPO advantages), not passed to add().
    """

    shape: tuple[int, ...] = ()
    dtype: type = np.float32
    computed: bool = False


class Buffer(ABC):
    """Fixed-capacity storage of named per-step fields in preallocated numpy arrays."""

    def __init__(self, capacity: int, fields: dict[str, Field], seed: int | None = None):
        if capacity < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity}")
        if not fields:
            raise ValueError("a buffer needs at least one field")
        self.capacity = capacity
        self.fields = fields
        self.data = {name: np.zeros((capacity, *field.shape), dtype=field.dtype) for name, field in fields.items()}
        self.size = 0  # number of filled rows
        self.rng = np.random.default_rng(seed)
        self._input_fields = {name for name, field in fields.items() if not field.computed}

    def add(self, **batch: np.ndarray) -> None:
        """Store a batch of rows (e.g. one per parallel env); every non-computed field must be given."""
        if set(batch) != self._input_fields:
            missing, unknown = self._input_fields - set(batch), set(batch) - self._input_fields
            raise KeyError(f"add() fields mismatch: missing {sorted(missing)}, unknown {sorted(unknown)}")
        lengths = {name: len(values) for name, values in batch.items()}
        n = next(iter(lengths.values()))
        if any(length != n for length in lengths.values()):
            raise ValueError(f"all fields need the same number of rows, got {lengths}")
        idx = self._write_indices(n)
        for name, values in batch.items():
            self.data[name][idx] = values
        self.size = min(self.size + n, self.capacity)

    def get(self, indices: np.ndarray) -> dict[str, np.ndarray]:
        """Return the given rows of every field (copies)."""
        return {name: values[indices] for name, values in self.data.items()}

    def __len__(self) -> int:
        return self.size

    @abstractmethod
    def _write_indices(self, n: int) -> np.ndarray:
        """Row indices where the next n rows are written (may wrap around or raise when full)."""
