#!/usr/bin/env python3
"""Compare a NumPy Taylor-series evolution with one exact CUDA-Q circuit.

The one three-qubit Hamiltonian in this exercise is

    H = alpha X0 X1 Z2.

It follows the statevector convention displayed throughout the lesson:
``|q2 q1 q0>``. By default the script prepares ``|001>``, then uses two approaches at
the same total time:

1. NumPy builds the full 8 by 8 matrix H and approximates
   U(t) = exp(-i H t) with its defining Taylor series. It applies that matrix
   to the input statevector.
2. A CUDA-Q circuit calls ``exp_pauli`` for this *one* Pauli word. CUDA-Q
   compiles that call to basis changes, a CNOT parity chain, Rz(2 alpha t),
   and uncomputation.

The final-state fidelity and phase-aligned statevector difference confirm that
the circuit implements the same evolution. The Taylor result approaches the
same answer as more terms are retained; no product formula is used here.
"""

from __future__ import annotations

import os

import cudaq
import numpy as np

NUM_QUBITS = 3
ALPHA = 0.70
TOTAL_TIME = 1.10
TAYLOR_TERMS = 16
PREPARED_INPUT = "001"  # Written in q2 q1 q0 order.
SHOW_MATRICES = False
PAULI_WORD_LABEL = "XXZ"  # CUDA-Q order: X0 X1 Z2.
PAULI_WORD = cudaq.pauli_word(PAULI_WORD_LABEL)

IDENTITY = np.eye(1 << NUM_QUBITS, dtype=np.complex128)
X = np.array([[0, 1], [1, 0]], dtype=np.complex128)
Z = np.diag([1, -1]).astype(np.complex128)


@cudaq.kernel
def pauli_word_evolution(evolution_angle: float,
                         word: cudaq.pauli_word, bits: list[int]):
    """Prepare a basis ket and exactly implement exp(-i alpha X0 X1 Z2 t)."""
    qubits = cudaq.qvector(NUM_QUBITS)
    for q in range(NUM_QUBITS):
        if bits[q] == 1:
            x(qubits[q])
    # exp_pauli(theta, q, P) implements exp(+i theta P). The negative angle
    # therefore produces the target exp(-i alpha * t * P).
    exp_pauli(evolution_angle, qubits, word)


def pauli_word_matrix() -> np.ndarray:
    """Return X0 X1 Z2 in q2-q1-q0 statevector display order."""
    return np.kron(np.kron(Z, X), X)


def prepared_state() -> np.ndarray:
    """Return the selected computational-basis input statevector."""
    if len(PREPARED_INPUT) != NUM_QUBITS or set(PREPARED_INPUT) - {"0", "1"}:
        raise ValueError("PREPARED_INPUT must be three bits in q2 q1 q0 order.")
    state = np.zeros(1 << NUM_QUBITS, dtype=np.complex128)
    state[int(PREPARED_INPUT, base=2)] = 1.0
    return state


def taylor_exponential(exponent: np.ndarray, terms: int) -> np.ndarray:
    """Approximate exp(exponent) with I + exponent + exponent^2/2! + ... ."""
    if terms < 1:
        raise ValueError("TAYLOR_TERMS must be at least 1.")

    result = IDENTITY.copy()
    term = IDENTITY.copy()
    # Each iteration turns the previous term into M^order / order!.
    for order in range(1, terms):
        term = term @ exponent / order
        result += term
    return result


def configure_target() -> str:
    """Use CUDA-Q's NVIDIA statevector simulator by default.

    CUDAQ_DEFAULT_SIMULATOR may explicitly select another installed target for
    local development. CUDAQ_TARGET_OPTION defaults to fp64 for a precise
    comparison with the NumPy reference.
    """
    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target("nvidia",
                         option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


def normalized_state(state: np.ndarray) -> tuple[np.ndarray, float]:
    """Return a normalized copy of ``state`` and its original norm."""
    norm = float(np.linalg.norm(state))
    if norm == 0.0:
        raise ValueError("Cannot normalize the zero statevector.")
    return state / norm, norm


def state_fidelity(first: np.ndarray, second: np.ndarray) -> float:
    """Return fidelity for normalized pure states."""
    return float(abs(np.vdot(first, second)) ** 2)


def phase_aligned_difference(reference: np.ndarray,
                             candidate: np.ndarray) -> float:
    """Return ||reference - candidate|| after removing a global phase."""
    overlap = np.vdot(reference, candidate)
    if abs(overlap) == 0.0:
        return float(np.linalg.norm(reference - candidate))
    aligned_candidate = candidate * np.exp(-1j * np.angle(overlap))
    return float(np.linalg.norm(reference - aligned_candidate))


def print_matrix(name: str, matrix: np.ndarray):
    """Print a small matrix at a readable precision."""
    print(f"{name} =")
    print(np.array2string(matrix, precision=3, suppress_small=True))


def main():
    pauli_word = pauli_word_matrix()
    hamiltonian = ALPHA * pauli_word
    exponent = -1j * hamiltonian * TOTAL_TIME
    taylor_approximation = taylor_exponential(exponent, TAYLOR_TERMS)
    input_state = prepared_state()
    taylor_state = taylor_approximation @ input_state
    # Truncation can change the norm. Keep that error and compare the normalized states.
    normalized_taylor_state, taylor_norm = normalized_state(taylor_state)
    phase = ALPHA * TOTAL_TIME
    rotation_angle = 2.0 * phase
    evolution_angle = -phase

    # PREPARED_INPUT is displayed q2 first; the circuit indexes bits q0 first.
    bits = [int(bit) for bit in reversed(PREPARED_INPUT)]
    target_name = configure_target()
    # get_state executes the kernel on the simulator and returns its final amplitudes.
    circuit_state = np.asarray(
        cudaq.get_state(pauli_word_evolution, evolution_angle, PAULI_WORD, bits),
        dtype=np.complex128)
    fidelity = state_fidelity(normalized_taylor_state, circuit_state)
    state_difference = phase_aligned_difference(normalized_taylor_state,
                                                 circuit_state)

    print("One Pauli word: NumPy Taylor series versus a CUDA-Q circuit")
    print("=" * 78)
    print("Hamiltonian:        H = alpha X0 X1 Z2")
    print(f"alpha:              {ALPHA:.3f}")
    print(f"total time:         {TOTAL_TIME:.3f}")
    print(f"Pauli phase:        alpha * t = {phase:.6f}")
    print(f"gate rotation angle: 2 * alpha * t = {rotation_angle:.6f}")
    print(f"prepared input:     |{PREPARED_INPUT}> (q2 q1 q0 order)")
    print(f"CUDA-Q target:      {target_name}")

    print("\nApproach 1 — NumPy Taylor-series approximation")
    print("U_Taylor = I + M + M^2/2! + ... , with M = -i H t")
    print(f"terms retained: {TAYLOR_TERMS} (through power {TAYLOR_TERMS - 1})")
    if SHOW_MATRICES:
        print_matrix("P = X0 X1 Z2", pauli_word)
        print_matrix("H = alpha P", hamiltonian)
        print_matrix("U_Taylor", taylor_approximation)
    else:
        print("constructed: an 8 by 8 Taylor approximation to the unitary "
              "(set SHOW_MATRICES = True to print it)")
    print(f"U_Taylor |{PREPARED_INPUT}> = "
          f"{np.array2string(taylor_state, precision=6)}")

    print("\nApproach 2 — exact CUDA-Q gate circuit")
    print("exp_pauli(-alpha * t, qubits, cudaq.pauli_word('XXZ'))")
    print("CUDA-Q expands this one-word exponential to its gate construction.")
    print(cudaq.draw(pauli_word_evolution, evolution_angle, PAULI_WORD, bits))
    print(f"U_circuit |{PREPARED_INPUT}> = "
          f"{np.array2string(circuit_state, precision=6)}")

    print("\nComparison")
    print(f"norm(Taylor state):                     {taylor_norm:.12f}")
    print(f"fidelity(normalized Taylor, circuit):   {fidelity:.12f}")
    print(f"phase-aligned state difference:         {state_difference:.3e}")
    print("\nAnswers")
    print(f"1. With {TAYLOR_TERMS} Taylor terms, norm error="
          f"{abs(taylor_norm - 1):.3e}, normalized fidelity={fidelity:.12f}, "
          f"and phase-aligned difference={state_difference:.3e}. "
          "Increasing the truncation order converges to the exact one-word "
          "circuit (until numerical precision limits agreement); the circuit "
          "itself has no Taylor or Trotter error.")


if __name__ == "__main__":
    main()
