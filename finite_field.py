"""Finite-field matrix rank for GF(2)-coded packet buffers.

Coding vectors in this framework are XOR combinations of source packets
(:func:`simulator.p_xor`), so they live in GF(2). Rank/decode/reward decisions
must therefore be evaluated in that finite field instead of over the reals:
floating-point SVD rank (``np.linalg.matrix_rank``) reports the three GF(2)
vectors [1, 1, 0], [1, 0, 1] and [0, 1, 1] as rank 3, although they sum to zero
modulo 2 and hence span only a rank-2 subspace. That mismatch inflates the
perceived rank gain and ends episodes before the destination can decode.
"""

from __future__ import annotations

import math

import numpy as np


# Coding vectors are XOR-based combinations of source packets, i.e. their
# coefficients live in GF(2). Change this only together with the coding scheme.
CODING_FIELD_SIZE = 2


def is_prime(value):
    """Return True when the integer ``value`` is a prime number."""
    if value < 2:
        return False
    for divisor in range(2, math.isqrt(value) + 1):
        if value % divisor == 0:
            return False
    return True


def finite_field_rank(matrix, field_size=CODING_FIELD_SIZE):
    """Compute the matrix rank over the prime field GF(field_size).

    Gaussian elimination is performed in the finite field: rows are swapped to
    find a pivot, the pivot row is normalised with its modular inverse, and all
    other rows are reduced modulo ``field_size``. ``field_size`` must be prime so
    that every non-zero field element has an inverse; the default GF(2) matches
    the XOR-based coding vectors used by this framework.

    Args:
        matrix: 1-D vector or 2-D matrix of finite integers (integral floats are
            accepted), each entry being a GF(field_size) coefficient.
        field_size: Size of the prime field, 2 by default.

    Returns:
        int: Rank of ``matrix`` over GF(field_size).

    Raises:
        ValueError: If ``field_size`` is not a prime >= 2, or if ``matrix`` is
            not a finite, integer-valued 1-D/2-D array.
    """
    modulus = int(field_size)
    if modulus < 2 or not is_prime(modulus):
        raise ValueError(
            f"field_size={field_size} 必须是大于等于 2 的素数，当前实现仅支持素域 GF(p)"
        )

    array = np.asarray(matrix)
    if array.size == 0:
        return 0
    if array.ndim == 1:
        array = array.reshape(1, -1)
    if array.ndim != 2:
        raise ValueError("matrix 必须是二维矩阵")
    if not np.all(np.isfinite(array)) or not np.all(array == np.rint(array)):
        raise ValueError("有限域矩阵中的元素必须是有限整数")

    reduced = np.mod(array.astype(np.int64), modulus)
    row_count, column_count = reduced.shape
    rank = 0

    for column in range(column_count):
        pivot_candidates = np.flatnonzero(reduced[rank:, column])
        if pivot_candidates.size == 0:
            continue

        pivot_row = rank + int(pivot_candidates[0])
        if pivot_row != rank:
            reduced[[rank, pivot_row]] = reduced[[pivot_row, rank]]

        # Normalise the pivot to 1 and eliminate this column from every other row.
        pivot_inverse = pow(int(reduced[rank, column]), -1, modulus)
        reduced[rank] = (reduced[rank] * pivot_inverse) % modulus

        column_values = reduced[:, column].copy()
        column_values[rank] = 0
        rows_to_reduce = np.flatnonzero(column_values)
        if rows_to_reduce.size:
            reduced[rows_to_reduce] = (
                reduced[rows_to_reduce]
                - np.outer(column_values[rows_to_reduce], reduced[rank])
            ) % modulus

        rank += 1
        if rank == row_count:
            break

    return rank
