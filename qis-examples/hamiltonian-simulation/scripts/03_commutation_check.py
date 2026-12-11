#!/usr/bin/env python3
"""Compare a one-pass Pauli circuit with direct CUDA-Q Dynamics evolution.

Each three-qubit case has H = A + B.  The circuit applies the exact
``exp_pauli`` circuit for A once and then the one for B once.  CUDA-Q Dynamics
instead evolves the complete H to the same final time.  The two statevectors
should agree when A and B commute, but need not agree when they do not.

The noncommuting pair reuses the detuning-like Z0 and exchange-like X0 X1
words from the two-site model.  The commuting comparison changes only the
second word to X1 X2, which has no support on q0.  q2 is otherwise a spectator
in the noncommuting case, so both comparisons use three qubits.
"""

from __future__ import annotations

from dataclasses import dataclass
import os

import cudaq
from cudaq import spin
from cudaq.dynamics import Schedule
import numpy as np

NUM_QUBITS = 3
TOTAL_TIME = 1.25
ALPHA = 0.4
BETA = 0.6
DYNAMICS_TIME_POINTS = 101

# CUDA-Q strings use q0, q1, q2 order from left to right.
A_WORD = "ZII"
NONCOMMUTING_B_WORD = "XXI"
COMMUTING_B_WORD = "IXX"

IDENTITY_1 = np.eye(2, dtype=np.complex128)
X = np.array([[0, 1], [1, 0]], dtype=np.complex128)
Z = np.diag([1, -1]).astype(np.complex128)


@dataclass(frozen=True)
class ComparisonCase:
    """Three representations of the same B term: circuit word, Dynamics operator, dense matrix."""

    label: str
    b_word: str
    b_operator: cudaq.SpinOperator
    b_matrix: np.ndarray


@cudaq.kernel
def one_pass_split(total_time: float, alpha: float, beta: float,
                   a_word: cudaq.pauli_word, b_word: cudaq.pauli_word):
    """Apply exp(-i B t) exp(-i A t), with A acting first on the state."""
    qubits = cudaq.qvector(NUM_QUBITS)
    # exp_pauli(theta, q, P) implements exp(+i theta P).  Negative angles
    # therefore implement the two desired e^{-i coefficient * P * t} steps.
    exp_pauli(-alpha * total_time, qubits, a_word)
    exp_pauli(-beta * total_time, qubits, b_word)


def configure_circuit_target():
    """Use CUDA-Q's NVIDIA simulator unless a development target is requested."""
    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)


def three_qubit_word(q0: np.ndarray, q1: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Return a word using CUDA-Q q0-q1-q2 notation and |q2 q1 q0> storage."""
    return np.kron(np.kron(q2, q1), q0)


def state_fidelity(reference: np.ndarray, candidate: np.ndarray) -> float:
    """Return pure-state fidelity, independent of a physically irrelevant phase."""
    return float(abs(np.vdot(reference, candidate)) ** 2)


def circuit_final_state(case: ComparisonCase) -> np.ndarray:
    """Return the state from the one-pass CUDA-Q exp_pauli circuit."""
    # The preceding case may have left CUDA-Q on Dynamics. Select the circuit
    # simulator before executing this case and collecting its final amplitudes.
    configure_circuit_target()
    state = cudaq.get_state(
        one_pass_split,
        TOTAL_TIME,
        ALPHA,
        BETA,
        cudaq.pauli_word(A_WORD),
        cudaq.pauli_word(case.b_word))
    return np.asarray(state, dtype=np.complex128).reshape(-1)


def dynamics_final_state(case: ComparisonCase) -> np.ndarray:
    """Directly evolve the full H=A+B with CUDA-Q Dynamics to TOTAL_TIME."""
    # The reference integrates A + B from the same |000⟩ input up to TOTAL_TIME.
    cudaq.set_target("dynamics")
    hamiltonian = ALPHA * spin.z(0) + BETA * case.b_operator
    initial_state = np.zeros(1 << NUM_QUBITS, dtype=np.complex128)
    initial_state[0] = 1.0  # |000> in q2 q1 q0 display order.
    result = cudaq.evolve(
        hamiltonian,
        {qubit: 2 for qubit in range(NUM_QUBITS)},
        Schedule(np.linspace(0.0, TOTAL_TIME, DYNAMICS_TIME_POINTS), ["t"]),
        cudaq.State.from_data(initial_state),
        integrator=cudaq.RungeKuttaIntegrator())
    final_state = result.final_state
    # CUDA-Q releases have exposed final_state as either a property or method.
    if callable(final_state):
        final_state = final_state()
    if final_state is None:
        raise RuntimeError("CUDA-Q Dynamics did not return a final state.")
    return np.asarray(final_state.to_numpy(), dtype=np.complex128).reshape(-1)


def commutator_norm(case: ComparisonCase) -> float:
    """Compute ||[A, B]||_F without printing any matrices."""
    a_matrix = ALPHA * three_qubit_word(Z, IDENTITY_1, IDENTITY_1)
    b_matrix = BETA * case.b_matrix
    commutator = a_matrix @ b_matrix - b_matrix @ a_matrix
    return float(np.linalg.norm(commutator, ord="fro"))


def run_case(case: ComparisonCase):
    """Report the circuit/Dynamics final-state agreement for one term pair."""
    circuit_state = circuit_final_state(case)
    try:
        dynamics_state = dynamics_final_state(case)
    except RuntimeError as error:
        raise RuntimeError(
            "Exercise 3 requires the CUDA-Q Dynamics target for its reference "
            "state. Run it on a system with a CUDA-visible NVIDIA GPU.") from error

    fidelity = state_fidelity(dynamics_state, circuit_state)
    print(f"{case.label:<34} {commutator_norm(case):14.6e} "
          f"{fidelity:14.10f}")
    return fidelity


def main():
    noncommuting = ComparisonCase(
        label="noncommuting: B = beta X0 X1",
        b_word=NONCOMMUTING_B_WORD,
        b_operator=spin.x(0) * spin.x(1),
        b_matrix=three_qubit_word(X, X, IDENTITY_1))
    commuting = ComparisonCase(
        label="commuting:    B = beta X1 X2",
        b_word=COMMUTING_B_WORD,
        b_operator=spin.x(1) * spin.x(2),
        b_matrix=three_qubit_word(IDENTITY_1, X, X))

    print("One-pass Pauli circuit versus direct CUDA-Q Dynamics")
    print("=" * 88)
    print("shared first term: A = alpha Z0")
    print("prepared input:    |000> (q2 q1 q0 order)")
    print(f"alpha = {ALPHA:.3f}, beta = {BETA:.3f}, final time = {TOTAL_TIME:.3f}")
    print("circuit:           exp(-i B t) exp(-i A t)  (A acts first)")
    print("reference:         CUDA-Q Dynamics evolves the complete H = A + B")
    print("\ncase                               ||[A, B]||_F       fidelity")

    noncommuting_fidelity = run_case(noncommuting)
    commuting_fidelity = run_case(commuting)

    print("\nAnswers")
    print(f"1. Commuting fidelity={commuting_fidelity:.10f}; "
          f"noncommuting fidelity={noncommuting_fidelity:.10f}. "
          "Commuting terms split exactly, apart from numerical error. "
          "Noncommutation removes that guarantee; special times or inputs "
          "can still agree.")
    print("\nTry changing TOTAL_TIME. The commuting fidelity should remain near 1, "
          "whereas the noncommuting fidelity generally changes with time.")


if __name__ == "__main__":
    main()
