"""Exercise 1 — distinguish a Hamiltonian from its unitary Pauli words.

Use small NumPy matrices to test which operators preserve lengths. Later
exercises use a CUDA-Q circuit to encode this kind of weighted sum.
"""

from __future__ import annotations

import numpy as np


# H_demo = 0.5 Z0 + 0.25 Z1 - 0.75 X0 X1.
# In a CUDA-Q word the first letter acts on q0: "ZI" is Z0 and "IZ" is Z1.
DEMO_TERMS: list[tuple[float, str]] = [
    (0.5, "ZI"),
    (0.25, "IZ"),
    (-0.75, "XX"),
]

# Dense matrix of the Hamiltonian in the problem statement, expressed in the
# same little-endian basis convention used by pauli_word_matrix().
DEMO_HAMILTONIAN = np.array([
    [0.75, 0.0, 0.0, -0.75],
    [0.0, -0.25, -0.75, 0.0],
    [0.0, -0.75, 0.25, 0.0],
    [-0.75, 0.0, 0.0, -0.75],
], dtype=np.complex128)

PAULI = {
    "I": np.eye(2, dtype=np.complex128),
    "X": np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128),
    "Z": np.diag([1.0, -1.0]).astype(np.complex128),
}


def pauli_word_matrix(word: str) -> np.ndarray:
    """Return a dense Pauli word in the lesson's CUDA-Q word convention."""
    matrix = np.array([[1.0]], dtype=np.complex128)
    # Dense matrix rows and columns use |q1 q0>, so q0 is the right factor.
    for letter in word:
        matrix = np.kron(PAULI[letter], matrix)
    return matrix


def unitarity_defect(matrix: np.ndarray) -> float:
    """Return ||M†M - I||_F; it is zero exactly for a unitary matrix."""
    identity = np.eye(matrix.shape[0], dtype=np.complex128)
    product = matrix.conj().T @ matrix
    return float(np.linalg.norm(product - identity))


def main() -> None:
    np.set_printoptions(precision=3, suppress=True)
    # Build H from its coefficients; the explicit matrix above is our reference.
    reconstructed_hamiltonian = sum(
        coefficient * pauli_word_matrix(word) for coefficient, word in DEMO_TERMS)

    print("Exercise 1 — A Hamiltonian is not a gate")
    print("H_demo = 0.5 Z0 + 0.25 Z1 - 0.75 X0 X1")
    print("\nEach unweighted Pauli word is unitary (P†P = I):")
    print(f"{'Coefficient':>11}  {'Pauli word':<10}  {'||P†P - I||_F':>14}  {'Unitary?':<8}")
    print(f"{'-' * 11}  {'-' * 10}  {'-' * 14}  {'-' * 8}")
    # Check each Pauli word separately before testing the sum.
    word_defects = []
    for coefficient, word in DEMO_TERMS:
        pauli_word = pauli_word_matrix(word)
        word_defect = unitarity_defect(pauli_word)
        answer = "yes" if word_defect < 1.0e-12 else "no"
        print(f"{coefficient:+11.2f}  {word:<10}  {word_defect:14.3e}  {answer:<8}")
        word_defects.append(word_defect)

    reconstruction_error = float(np.linalg.norm(
        reconstructed_hamiltonian - DEMO_HAMILTONIAN))
    hamiltonian_defect = unitarity_defect(reconstructed_hamiltonian)
    hamiltonian_answer = "yes" if hamiltonian_defect < 1.0e-12 else "no"

    print("\nCoefficient-weighted sum H_demo:\n")
    for row in reconstructed_hamiltonian.real:
        print("    [" + "  ".join(f"{value:7.3f}" for value in row) + "]")
    print(f"\n  {'||H_demo† H_demo - I||_F':<26} {hamiltonian_defect:.3e}")
    print(f"  {'H_demo unitary?':<26} {hamiltonian_answer}")

    assert max(word_defects) < 1.0e-12
    assert reconstruction_error < 1.0e-12
    assert hamiltonian_defect > 1.0e-3

    print("\nAnswers\n")
    print("1. All three unweighted Pauli words are unitary (P†P = I).")
    print(f"   Largest unitarity defect: {max(word_defects):.3e}.")
    print("\n2. Gates must be unitary. This coefficient-weighted sum is not:")
    print(f"   ||H_demo† H_demo - I||_F = {hamiltonian_defect:.3e}.")
    print("   A weighted sum of unitary matrices need not be unitary,")
    print("   even when the terms commute.")
    print("\nConnection to Trotter products\n")
    print("   exp(-itH) is unitary for Hermitian H and real t.")
    print("   Here, Z0 and Z1 each fail to commute with X0 X1. This causes")
    print("   Trotter approximation error when replacing exp(-itH) with")
    print("   a product of individual term exponentials.")
    print("   Hamiltonian Simulation with Product Formulas (from the repository root):\n"
          "   qis-examples/hamiltonian-simulation/lesson.md")


if __name__ == "__main__":
    main()
