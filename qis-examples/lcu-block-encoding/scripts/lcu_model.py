"""Shared teaching model and exact helpers for the LCU block encoding exercises.

The quantum work belongs to CUDA-Q / CUDA-Q Algorithms. NumPy appears here
only to build independent, tiny dense references.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

import cudaq
import numpy as np


BASELINE_TERMS: list[tuple[float, str]] = [
    (0.3, "II"),
    (0.6, "ZI"),
    (0.6, "IZ"),
    (-0.8, "XX"),
]

# In each word, letter j acts on qubit j. Both the circuit and dense
# reference read this representation, including the signs of the coefficients.
# A small, signed one-qubit Hamiltonian for Exercise 3:
# H = 0.50 I + 0.75 X - 0.25 Y + 1.00 Z, with alpha = 2.50.
#
# The widget can represent these same four signed coefficients, but the
# exercise treats this as its own input instance.
EXERCISE_TERMS: dict[str, float] = {
    "I": 0.50,
    "X": 0.75,
    "Y": -0.25,
    "Z": 1.00,
}

# A four-site, open, inhomogeneous transverse-field Ising chain:
# H = sum_i h_i X_i - sum_i J_i Z_i Z_(i+1).
#
# The weak field and weak final bond model a nonuniform chain.  They make the
# approximation introduced by coefficient thresholding visible without making
# the 16-dimensional dense reference impractical for an instructional check.
THRESHOLD_TFIM_TERMS: list[tuple[float, str]] = [
    (1.00, "XIII"),
    (0.80, "IXII"),
    (0.25, "IIXI"),
    (0.08, "IIIX"),
    (-0.90, "ZZII"),
    (-0.30, "IZZI"),
    (-0.06, "IIZZ"),
]

_PAULI = {
    "I": np.eye(2, dtype=np.complex128),
    "X": np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128),
    "Y": np.array([[0.0, -1.0j], [1.0j, 0.0]], dtype=np.complex128),
    "Z": np.diag([1.0, -1.0]).astype(np.complex128),
}


def configure_target() -> str:
    """Use the CUDA-Q GPU simulator by default; permit an explicit fallback."""
    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target("nvidia",
                         option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


def numerical_tolerance() -> float:
    """Comparison tolerance consistent with the selected CUDA-Q precision."""
    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    option = os.environ.get("CUDAQ_TARGET_OPTION", "fp64").lower()
    if target == "nvidia" and option == "fp32":
        return 2.0e-5
    return 2.0e-10


def model_terms(c: float = 0.3,
                h: float = 0.6,
                coupling: float = -0.8) -> list[tuple[float, str]]:
    """Return the ordered terms for c I + h(Z0 + Z1) + coupling X0 X1."""
    return [(float(c), "II"), (float(h), "ZI"), (float(h), "IZ"),
            (float(coupling), "XX")]


def pauli_word_matrix(word: str) -> np.ndarray:
    """Build a matrix whose basis is ordered |q_(n-1)...q_0>."""
    # Read q0 first and place each subsequent Pauli on the left. Thus a
    # CUDA-Q word like "XI" becomes I ⊗ X in the displayed matrix basis.
    matrix = np.array([[1.0]], dtype=np.complex128)
    for label in word:
        matrix = np.kron(_PAULI[label], matrix)
    return matrix


def dense_hamiltonian(terms: Iterable[tuple[float, str]]) -> np.ndarray:
    """Independent dense matrix for the small-model checks."""
    pairs = list(terms)
    if not pairs:
        raise ValueError("at least one Pauli term is required")
    width = len(pairs[0][1])
    if any(len(word) != width for _, word in pairs):
        raise ValueError("all Pauli words must have the same width")
    dimension = 2**width
    matrix = np.zeros((dimension, dimension), dtype=np.complex128)
    for coefficient, word in pairs:
        matrix += coefficient * pauli_word_matrix(word)
    return matrix


def basis_state(index: int, num_qubits: int = 2) -> np.ndarray:
    """Prepare a classical reference vector with unit amplitude at one index."""
    state = np.zeros(1 << num_qubits, dtype=np.complex128)
    state[index] = 1.0
    return state


def plus_plus_state() -> np.ndarray:
    """The two-qubit |++> state in CUDA-Q statevector order."""
    return np.ones(4, dtype=np.complex128) / 2.0


def chebyshev_matrix(matrix: np.ndarray, order: int) -> np.ndarray:
    """Return T_order(matrix) by the matrix Chebyshev recurrence."""
    if order < 0:
        raise ValueError("order must be non-negative")
    identity = np.eye(matrix.shape[0], dtype=np.complex128)
    if order == 0:
        return identity
    if order == 1:
        return matrix.copy()
    previous, current = identity, matrix.copy()
    for _ in range(2, order + 1):
        previous, current = current, 2.0 * matrix @ current - previous
    return current


def label(index: int, num_qubits: int = 2) -> str:
    """Display a basis index as |q_(n-1)...q_0>, matching lesson prose."""
    return f"|{index:0{num_qubits}b}>"


def nonzero_amplitudes(state: np.ndarray, tolerance: float = 1.0e-6) -> str:
    """Compact basis-state display, inferring the register width from state."""
    dimension = len(state)
    if dimension < 1 or dimension & (dimension - 1):
        raise ValueError("state length must be a positive power of two")
    num_qubits = (dimension - 1).bit_length()
    items = [f"{amplitude.real:+.6f}{amplitude.imag:+.6f}i "
             f"{label(index, num_qubits)}"
             for index, amplitude in enumerate(state)
             if abs(amplitude) > tolerance]
    return ", ".join(items) if items else "0"
