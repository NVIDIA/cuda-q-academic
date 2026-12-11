"""Shared detuned-exchange model and exact small-model diagnostics.

The Hamiltonian is the two-site XY exchange model in a rotating frame.  It
describes one excitation moving between two coupled spin-1/2 systems, qubits,
or sites.  The two-qubit size is deliberate: dense diagonalization gives a
trusted teaching oracle here, but it is not a scalable dynamics method.
"""

from __future__ import annotations

import numpy as np
import cudaq

NUM_QUBITS = 2
FINAL_TIME = 2.00
TIME_POINTS = 41

DETUNING = 0.8
COUPLING = 1.2


def dense_hamiltonian() -> np.ndarray:
    """Return the exact 4 by 4 matrix in CUDA-Q's little-endian convention."""
    return sum((coefficient * matrix
                for coefficient, matrix in pauli_term_matrices()),
               np.zeros((1 << NUM_QUBITS, 1 << NUM_QUBITS), dtype=np.complex128))


def spin_hamiltonian() -> cudaq.SpinOperator:
    """Return the shared two-qubit detuned-exchange Hamiltonian.

    ``DETUNING`` is the qubit-frequency mismatch and ``COUPLING`` is the
    exchange strength.  The XX and YY terms conserve the single excitation
    while moving it between q0 and q1.
    """
    from cudaq import spin
    detuning_term = DETUNING / 2 * (spin.z(0) - spin.z(1))
    exchange_term = COUPLING / 2 * (
        spin.x(0) * spin.x(1) + spin.y(0) * spin.y(1))
    return detuning_term + exchange_term


def pauli_term_matrices() -> tuple[tuple[float, np.ndarray], ...]:
    """Return the four Pauli terms in the declared product-formula order.

    Matrix factors run q1 then q0, while CUDA-Q statevector indices use q0 as
    the least-significant bit. The order matches the written Hamiltonian;
    magnitude ordering moves the two larger exchange terms first.
    """
    identity = np.eye(2, dtype=np.complex128)
    x = np.array([[0, 1], [1, 0]], dtype=np.complex128)
    y = np.array([[0, -1j], [1j, 0]], dtype=np.complex128)
    z = np.diag([1, -1]).astype(np.complex128)

    def word(q1: np.ndarray, q0: np.ndarray) -> np.ndarray:
        return np.kron(q1, q0)

    return (
        (DETUNING / 2, word(identity, z)),
        (-DETUNING / 2, word(z, identity)),
        (COUPLING / 2, word(x, x)),
        (COUPLING / 2, word(y, y)),
    )


def prepared_input_state() -> np.ndarray:
    """Return ``|01>``: an excitation on q0 in q1-q0 display order."""
    state = np.zeros(1 << NUM_QUBITS, dtype=np.complex128)
    state[1] = 1.0
    return state


def exact_trajectory(initial_state: np.ndarray,
                     times: np.ndarray) -> list[np.ndarray]:
    """Evolve by diagonalizing the four-dimensional teaching matrix.

    This calculates ``exp(-i H t)`` to ordinary floating-point precision for
    this tiny model.  It is an oracle for the exercise, not a scalable
    replacement for quantum or GPU-accelerated simulation.
    """
    eigenvalues, eigenvectors = np.linalg.eigh(dense_hamiltonian())
    initial_in_eigenbasis = eigenvectors.conj().T @ initial_state
    states = []
    for time in times:
        # An energy component E acquires phase exp(-iEt). Rotate back to the qubit basis.
        phases = np.exp(-1j * eigenvalues * float(time))
        state = eigenvectors @ (phases * initial_in_eigenbasis)
        states.append(np.asarray(state, dtype=np.complex128))
    return states


def fidelity(left: np.ndarray, right: np.ndarray) -> float:
    """Pure-state fidelity, insensitive to a global phase."""
    return float(abs(np.vdot(left, right))**2)


def q1_excitation_probability(state: np.ndarray) -> float:
    """Return the probability of finding the conserved excitation on q1."""
    probabilities = np.abs(state)**2
    # In |q1 q0⟩ order, entries with the second-lowest bit set have q1 = 1.
    q1_is_excited = (np.arange(state.size) & 2) != 0
    return float(probabilities[q1_is_excited].sum())
