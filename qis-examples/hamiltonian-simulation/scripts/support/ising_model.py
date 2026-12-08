"""Two-qubit transverse-field Ising model used in Exercise 5.

The intentionally small model has three noncommuting Pauli terms.  The
``|++>`` input and ``<Z0 Z1>`` correlation make a useful equal-resource
comparison between first- and symmetric-second-order product formulas.
"""

from __future__ import annotations

import cudaq
import numpy as np

NUM_QUBITS = 2
FINAL_TIME = 1.0


def spin_hamiltonian() -> cudaq.SpinOperator:
    """Return H = Z0 Z1 + X0 + X1 with unit coefficients."""
    from cudaq import spin
    return spin.z(0) * spin.z(1) + spin.x(0) + spin.x(1)


def prepared_input_state() -> np.ndarray:
    """Return |++> in CUDA-Q's two-qubit statevector convention."""
    return np.full(1 << NUM_QUBITS, 0.5, dtype=np.complex128)


def zz_correlation(state: np.ndarray) -> float:
    """Return <Z0 Z1>, whose eigenvalues are +1, -1, -1, +1."""
    # Equal bits (00 or 11) contribute +1; opposite bits (01 or 10) contribute −1.
    probabilities = np.abs(state)**2
    return float(probabilities[0] - probabilities[1] - probabilities[2]
                 + probabilities[3])
