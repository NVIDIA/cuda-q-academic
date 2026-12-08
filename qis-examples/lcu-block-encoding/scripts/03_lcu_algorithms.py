"""Exercise 3 — prepare and verify a small LCU block encoding.

PauliLCU constructs a circuit from a signed one-qubit Hamiltonian. Simulate
the circuit on |0> and compare its zero-label component with H|0>/alpha.
"""

from __future__ import annotations

import cudaq
import numpy as np

from cudaq_algorithms import PauliLCU, sim_utils

from lcu_model import (EXERCISE_TERMS, basis_state, configure_target,
                       dense_hamiltonian, numerical_tolerance)


def format_vector(vector: np.ndarray) -> str:
    """Return a compact, readable complex-vector display."""
    return np.array2string(
        np.asarray(vector), precision=6, suppress_small=True, max_line_width=88)


def main() -> None:
    print(f"CUDA-Q target: {configure_target()}")
    tolerance = numerical_tolerance()

    # Classical reference: form a 2-by-2 H and the system input vector |0>.
    # PauliLCU will receive the same coefficients in their original dictionary.
    terms = EXERCISE_TERMS
    psi = basis_state(0, num_qubits=1)
    hamiltonian = dense_hamiltonian(
        [(coefficient, word) for word, coefficient in terms.items()])

    print("\nExercise instance")
    print(" H = 0.50 I + 0.75 X - 0.25 Y + 1.00 Z")
    print(" |psi> = |0>")

    print("\nA. Build an LCU encoding")
    print(" input to PauliLCU : a signed {Pauli word: coefficient} dictionary")
    print(" output from PauliLCU: an object whose |00>-label block is H / alpha")
    # This host-side object records the label width, terms and normalization.
    encoding = PauliLCU(terms)
    print(" API: PauliLCU(terms)")
    print(f" returned object type: {type(encoding).__name__} (not a CUDA-Q kernel)")
    print(" retained terms:")
    for coefficient, word in encoding.terms:
        print(f"   {coefficient:+.2f} {word}")
    print(f" system qubits : {encoding.num_system}")
    print(f" label ancillas: {encoding.num_ancilla}")
    print(f" alpha         : {encoding.alpha:.6f}")

    print("\nB. Run the complete LCU kernel")
    print(" APIs: encoding.encode_kernel(), cudaq.get_state()")
    encoding_kernel = encoding.encode_kernel()
    print(" encode_kernel() returns a CUDA-Q kernel containing")
    print(" PREPARE--SELECT--UNPREPARE")
    print(" cudaq.get_state() runs that complete kernel from |00>|psi>")
    # Supply only the system input. The kernel also allocates zeroed label
    # qubits, which select a Pauli word during the controlled operation.
    input_state = sim_utils.state_from(psi)
    full_state = cudaq.get_state(encoding_kernel, input_state)
    full_state = np.asarray(full_state, dtype=np.complex128)
    print(f" full statevector after all three stages ({len(full_state)} amplitudes):")
    print(f" {format_vector(full_state)}")

    print("\nC. Extract and verify the target subspace")
    print(" good_subspace() keeps the amplitudes with label ancillas in |00>")
    print(" that unnormalized component should be H|psi> / alpha")
    print(" API: sim_utils.good_subspace(encoding, full_state)")
    # Inspect the simulator amplitudes for label 00. Their squared norm is
    # the probability of observing 00, so keep their original normalization.
    flagged_component = np.asarray(
        sim_utils.good_subspace(encoding, full_state), dtype=np.complex128)
    expected_component = hamiltonian @ psi / encoding.alpha
    block_error = float(np.max(np.abs(flagged_component - expected_component)))
    flagged_probability = float(np.vdot(flagged_component, flagged_component).real)
    expected_probability = float(
        np.vdot(expected_component, expected_component).real)
    other_label_probability = 1.0 - flagged_probability

    print(f" H|psi>/alpha expected: {format_vector(expected_component)}")
    print(f" flagged component     : {format_vector(flagged_component)}")
    print(f" max |observed - expected|: {block_error:.3e}")
    print(f" P(label = 00)            : {flagged_probability:.6f}")
    print(f" P(nonzero label)          : {other_label_probability:.6f}")

    assert encoding.num_system == 1
    assert encoding.num_ancilla == 2
    assert np.isclose(encoding.alpha, 2.5)
    assert block_error < tolerance
    assert abs(flagged_probability - expected_probability) < tolerance

    print("\nPASS — PauliLCU reproduces the expected H|0>/alpha component.")

    print("\nAnswers")
    print(f"1. {type(encoding).__name__}: {encoding.num_system} system qubit, "
          f"{encoding.num_ancilla} label ancillas, alpha={encoding.alpha:.2f}. "
          f"The {encoding.num_terms} one-qubit terms need that many label states; "
          "alpha is the sum of absolute coefficients.")
    print("2. encode_kernel() followed by cudaq.get_state() runs all three stages; "
          f"the joint state has {full_state.size} amplitudes (shown in B).")
    print(f"3. Residual {block_error:.3e}: the target component matches H|0>/alpha "
          "to numerical precision for this input. "
          f"P(zero label)={flagged_probability:.6f}; "
          f"P(other labels)={other_label_probability:.6f}. "
          "Other labels are part of the unitary output, not simulation error.")


if __name__ == "__main__":
    main()
