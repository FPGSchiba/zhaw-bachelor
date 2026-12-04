"""Tests for the Buffer base class, using a ring buffer (DQN-style) and an append-only buffer (PPO-style)."""

import numpy as np
import pytest

from lunar_lab import Buffer, Field

FIELDS = {"states": Field(shape=(3,)), "actions": Field(dtype=np.int64), "rewards": Field()}


class RingBuffer(Buffer):
    def __init__(self, capacity: int, fields: dict[str, Field] = FIELDS):
        super().__init__(capacity, fields, seed=0)
        self.ptr = 0

    def _write_indices(self, n: int) -> np.ndarray:
        idx = (self.ptr + np.arange(n)) % self.capacity
        self.ptr = (self.ptr + n) % self.capacity
        return idx


class AppendBuffer(Buffer):
    def _write_indices(self, n: int) -> np.ndarray:
        if self.size + n > self.capacity:
            raise OverflowError("buffer full")
        return np.arange(self.size, self.size + n)


def rows(n: int, start: int = 0) -> dict[str, np.ndarray]:
    return {
        "states": np.full((n, 3), start, dtype=np.float32) + np.arange(n)[:, None],
        "actions": np.arange(start, start + n),
        "rewards": np.ones(n),
    }


@pytest.mark.unit
class TestBuffer:
    def test_preallocates_fields_with_shapes_and_dtypes(self):
        buffer = RingBuffer(5)
        assert buffer.data["states"].shape == (5, 3) and buffer.data["states"].dtype == np.float32
        assert buffer.data["actions"].shape == (5,) and buffer.data["actions"].dtype == np.int64
        assert len(buffer) == 0

    def test_add_and_get(self):
        buffer = RingBuffer(5)
        buffer.add(**rows(3))
        batch = buffer.get(np.array([0, 2]))
        np.testing.assert_array_equal(batch["actions"], [0, 2])
        np.testing.assert_array_equal(batch["states"][1], [2, 2, 2])
        assert len(buffer) == 3

    def test_ring_overwrites_oldest_and_size_saturates(self):
        buffer = RingBuffer(5)
        buffer.add(**rows(4, start=0))
        buffer.add(**rows(3, start=10))
        assert buffer.data["actions"].tolist() == [11, 12, 2, 3, 10]
        assert len(buffer) == 5

    def test_get_returns_copies(self):
        buffer = RingBuffer(3)
        buffer.add(**rows(2))
        batch = buffer.get(np.array([0]))
        batch["actions"][0] = 99
        assert buffer.data["actions"][0] == 0

    def test_append_buffer_raises_when_full(self):
        buffer = AppendBuffer(4, FIELDS)
        buffer.add(**rows(4))
        with pytest.raises(OverflowError):
            buffer.add(**rows(1))

    def test_missing_or_unknown_field_is_rejected(self):
        buffer = RingBuffer(5)
        with pytest.raises(KeyError, match="missing \\['rewards'\\]"):
            buffer.add(states=np.zeros((1, 3)), actions=np.zeros(1))
        with pytest.raises(KeyError, match="unknown \\['reward'\\]"):
            buffer.add(states=np.zeros((1, 3)), actions=np.zeros(1), rewards=np.zeros(1), reward=np.zeros(1))

    def test_mismatched_row_counts_are_rejected(self):
        with pytest.raises(ValueError):
            RingBuffer(5).add(states=np.zeros((2, 3)), actions=np.zeros(3), rewards=np.zeros(2))

    def test_computed_fields_are_stored_but_not_passed_to_add(self):
        fields = {**FIELDS, "advantages": Field(computed=True)}
        buffer = AppendBuffer(4, fields)
        buffer.add(**rows(4))  # no "advantages" needed
        buffer.data["advantages"][:] = [1.0, 2.0, 3.0, 4.0]
        np.testing.assert_array_equal(buffer.get(np.array([3]))["advantages"], [4.0])
        with pytest.raises(KeyError):
            AppendBuffer(4, fields).add(**rows(1), advantages=np.zeros(1))

    def test_rejects_bad_construction(self):
        with pytest.raises(ValueError):
            RingBuffer(0)
        with pytest.raises(ValueError):
            AppendBuffer(5, {})

    def test_rng_is_seeded(self):
        assert RingBuffer(5).rng.integers(0, 1000) == RingBuffer(5).rng.integers(0, 1000)
