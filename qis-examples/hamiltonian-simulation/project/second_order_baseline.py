# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES.
# SPDX-FileCopyrightText: Copyright (c) 2026 CUDA-Q Academic Lessons contributors.
# SPDX-License-Identifier: Apache-2.0
"""Editable project baseline: a symmetric second-order product-formula block.

This kernel is the standalone second-order branch of CUDA-Q Algorithms 0.1's
``trotter.apply_trotter`` implementation, retained under Apache-2.0. Upstream
source: https://github.com/NVIDIA/cudaq-algorithms/blob/main/python/cudaq_algorithms/trotter.py#L114-L119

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
