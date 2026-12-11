"""Exercise 3: compare explicit NumPy polynomials with CUDA-Q walk outputs.

Run: python scripts/01_walk_blocks.py
NumPy is a small classical reference; CUDA-Q executes the quantum circuits.
"""
import time

import cudaq
import numpy as np
from cudaq_algorithms import PauliLCU, Walk, sim_utils

from walk_support import TERMS, configure_target, preparation


def zero_label_output(walk, steps, input_name):
    """Run the circuit and inspect its unnormalized zero-label system vector."""
    # The preparation callback acts on the system qubit. The walk supplies
    # the label register and applies the requested number of steps.
    circuit = walk.kernel(power=steps, uncompute=True,
                          state_prep=preparation(input_name))
    # Final UNPREPARE expresses the label in the computational basis.
    # The simulator returns amplitudes for every label; keep just label zero below.
    joint_state = cudaq.get_state(circuit)
    np.testing.assert_allclose(np.linalg.norm(np.asarray(joint_state)), 1,
                               atol=1e-10, rtol=0)
    return sim_utils.good_subspace(walk.encoding, joint_state)


def main():
    start = time.perf_counter()
    configure_target(auto_select=True)
    np.set_printoptions(precision=6, suppress=True)

    # 1. Build the same Hamiltonian in NumPy and as a Pauli-LCU encoding.
    I = np.eye(2, dtype=complex)
    X = np.array([[0, 1], [1, 0]], dtype=complex)
    Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
    Z = np.array([[1, 0], [0, -1]], dtype=complex)
    H = 0.50 * I + 0.75 * X - 0.25 * Y + 1.00 * Z
    # The quantum circuit takes signed Pauli terms; the dense H above provides
    # an independent check of its action.
    encoding = PauliLCU(TERMS)
    walk = Walk(encoding)
    A = H / encoding.alpha  # alpha = sum of absolute coefficients = 2.50
    print(f"\nalpha = {encoding.alpha}; H/alpha =\n{A}")

    # 2. In this library convention the zero-label block equals T_k(-A).
    # Use @ for matrix products in the polynomial.
    expected = {
        1: -A,
        2: 2 * (A @ A) - I,
        3: -4 * (A @ A @ A) + 3 * A,
    }
    names = {1: "-A", 2: "2 A^2 - I", 3: "-4 A^3 + 3 A"}

    # 3. A matrix's columns are its outputs on |0> and |1>.
    # Obtain both columns from actual CUDA-Q runs; do not normalize them.
    for steps in (1, 2, 3):
        column_0 = zero_label_output(walk, steps, "0")
        column_1 = zero_label_output(walk, steps, "1")
        actual = np.column_stack([column_0, column_1])
        print(f"\nk = {steps}: NumPy prediction {names[steps]}\n{expected[steps]}")
        print(f"CUDA-Q zero-label block:\n{actual}")
        print(f"Maximum entry error: {np.max(abs(actual - expected[steps])):.2e}")
        np.testing.assert_allclose(actual, expected[steps], atol=1e-10, rtol=0)

    # The two-step walk is a polynomial in A, rather than A squared alone.
    print(f"\nFor comparison, A^2 alone:\n{A @ A}")

    print("These complex amplitudes are simulator diagnostics, not sampled data.")
    print(f"\nChecks passed; elapsed {time.perf_counter() - start:.2f} s.")


if __name__ == "__main__":
    main()
