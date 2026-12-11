# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES.
# SPDX-FileCopyrightText: Copyright (c) 2026 CUDA-Q Academic Lessons contributors.
# SPDX-License-Identifier: Apache-2.0
"""Editable project baseline: a symmetric second-order product-formula block.

This kernel is the standalone second-order branch of CUDA-Q Algorithms'
``trotter.apply_trotter`` implementation, retained under Apache-2.0. Upstream
source: https://github.com/NVIDIA/cudaq-algorithms/blob/a55da5c191f7b9dcd1e1aa23c5a62e4201c795c8/python/cudaq_algorithms/trotter.py#L114-L119

The caller supplies a prepared register. In each time slice the kernel
applies every term for half the slice duration in forward order, then does
the same in reverse order. It acts on the register in place, so the caller
can choose which observable to measure afterward.

Keep an unmodified copy as the project's baseline. Copy this file before
changing a term sequence or composition, then validate every proposed formula
against the frozen reference and resource budget.
"""

from __future__ import annotations

import cudaq


@cudaq.kernel
def apply_symmetric_second_order(coefficients: list[float],
                                 words: list[cudaq.pauli_word], time: float,
                                 steps: int, qubits: cudaq.qview):
    """Apply S2(time / steps) repeatedly to an already allocated register."""
    if steps > 0 and len(coefficients) == len(words):
        n = len(words)
        dt = time / steps
        for _ in range(steps):
            for i in range(n):
                exp_pauli(-0.5 * dt * coefficients[i], qubits, words[i])
            for j in range(n):
                i = n - 1 - j
                exp_pauli(-0.5 * dt * coefficients[i], qubits, words[i])
