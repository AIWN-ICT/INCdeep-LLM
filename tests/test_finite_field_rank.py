"""Unit tests for the finite-field rank used by reward and decode decisions.

Run directly (``python3 tests/test_finite_field_rank.py``) or with pytest.
Only numpy is required; torch / LLM dependencies are not imported here.
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from finite_field import CODING_FIELD_SIZE, finite_field_rank  # noqa: E402
from simulator import forward_data  # noqa: E402


class _FakeNode:
    """Minimal stand-in for ``node.NODE`` used by ``forward_data``."""

    def __init__(self, K, M, datamemory=None):
        self.datamemory = list(datamemory or [])
        self.packet = []
        self.received_source_send_ids = set()
        self.receivememory = np.zeros((M, K))
        self.receivelen = 0
        self.receive_flag = False


def test_gf2_rank_differs_from_real_rank():
    """Three GF(2) vectors that sum to zero span rank 2, not rank 3."""
    matrix = [[1, 1, 0], [1, 0, 1], [0, 1, 1]]
    assert finite_field_rank(matrix, 2) == 2
    assert int(np.linalg.matrix_rank(np.array(matrix, dtype=float))) == 3


def test_gf3_rank_uses_modular_arithmetic():
    """A determinant that vanishes modulo 3 lowers the rank from 2 to 1."""
    assert finite_field_rank([[1, 2], [2, 1]], 3) == 1
    assert finite_field_rank([[1, 2], [2, 1]], 5) == 2


def test_gf2_rank_matches_bitmask_reference():
    """Random GF(2) matrices agree with an independent bitmask elimination."""
    rng = np.random.default_rng(0)
    for _ in range(200):
        matrix = rng.integers(0, 2, size=(rng.integers(1, 7), rng.integers(1, 7)))
        basis = {}
        expected = 0
        for row in matrix:
            mask = 0
            for column, value in enumerate(row):
                if int(value) % 2:
                    mask |= 1 << column
            while mask:
                pivot = mask.bit_length() - 1
                if pivot in basis:
                    mask ^= basis[pivot]
                else:
                    basis[pivot] = mask
                    expected += 1
                    break
        assert finite_field_rank(matrix, 2) == expected


def test_edge_cases():
    """Empty, zero, identity, 1-D, and integral-float inputs are handled."""
    assert finite_field_rank([], 2) == 0
    assert finite_field_rank(np.zeros((0, 5)), 2) == 0
    assert finite_field_rank(np.zeros((3, 4)), 2) == 0
    assert finite_field_rank(np.eye(4), 2) == 4
    assert finite_field_rank([1, 0, 1], 2) == 1
    assert finite_field_rank([[1.0, 0.0], [0.0, 1.0]], 2) == 2
    # 3 == 1 (mod 2): entries are reduced before elimination.
    assert finite_field_rank([[3, 0], [0, 3]], 2) == 2
    assert CODING_FIELD_SIZE == 2


def test_invalid_inputs_raise():
    """Non-prime fields and non-integral matrices are rejected."""
    for field_size in (0, 1, 4, 6):
        try:
            finite_field_rank([[1, 0]], field_size)
        except ValueError:
            continue
        raise AssertionError(f"field_size={field_size} should be rejected")
    for bad_matrix in ([[0.5, 1.0]], [[np.nan]], [[np.inf]]):
        try:
            finite_field_rank(bad_matrix, 2)
        except ValueError:
            continue
        raise AssertionError(f"matrix {bad_matrix} should be rejected")


def test_forward_data_rewards_gf2_rank_gain():
    """forward_data must not reward packets that add no GF(2) rank."""
    K, M = 3, 2
    # Receiver already holds two independent GF(2) rows: rank 2 over GF(2).
    nodelist = [
        _FakeNode(K, M),
        _FakeNode(K, M, datamemory=[[1, 1, 0], [1, 0, 1]]),
    ]
    neighbor_M = [[0, 1], [0, 0]]
    links = np.array([[0.0, 1.0], [0.0, 0.0]])  # rand > 1.0 is never true -> delivery

    # [0, 1, 1] is the sum of both buffered rows modulo 2 -> no GF(2) rank gain.
    data = np.array([0, 1, 1], dtype=float)
    before = np.array(nodelist[1].datamemory, dtype=float)
    real_rank_before = int(np.linalg.matrix_rank(before))
    real_rank_after = int(np.linalg.matrix_rank(np.vstack([before, data])))
    assert finite_field_rank(before, 2) == 2
    assert finite_field_rank(np.vstack([before, data]), 2) == 2
    assert real_rank_after > real_rank_before  # the real-valued rank overestimates

    reward = forward_data(nodelist, links, neighbor_M, node_id=0, data=data, K=K, M=M, extrinsic_reward=1)
    assert reward == -1, f"expected no GF(2) rank gain (reward -1), got {reward}"
    assert nodelist[1].datamemory[-1].tolist() == data.tolist()


if __name__ == "__main__":
    for name, func in sorted(globals().items()):
        if name.startswith("test_") and callable(func):
            func()
            print(f"ok  {name}")
    print("all tests passed")
