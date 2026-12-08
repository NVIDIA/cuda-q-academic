#!/usr/bin/env python3
"""Exercise 3 — inspect an H2 X-DF factorization with CUDA-Q Algorithms.

This script uses the H2/STO-3G ERI tensor from Exercise 1: restricted
Hartree--Fock molecular orbitals at an H--H separation of 1.4 Bohr. The values
are rounded to six decimal places so every matrix remains easy to read. It
follows the conceptual stages of double factorization with the provided API:

1. arrange the ERIs as an (n, n, n, n) chemist-notation tensor;
2. reshape and first-factor it through explicit_double_factorization;
3. diagonalize every leaf (performed inside the API);
4. expose the leaf matrices L^t, rotations U^t, and cores Z^t; and
5. reconstruct the ERIs.

The eigendecomposition option gives a transparent first factorization. The
default X-DF first factorization is pivoted Cholesky, which is equally valid
for real ERIs but may produce different, non-unique intermediate leaves.
"""

from __future__ import annotations

import numpy as np

from cudaq_algorithms import double_factorization as df


# The pair order used to display the H2 ERI supermatrix is
# (00), (01), (10), (11).
PAIR_ORDER = ((0, 0), (0, 1), (1, 0), (1, 1))
H2_SUPERMATRIX = np.array([
    [0.674594, 0.0,      0.0,      0.663564],
    [0.0,      0.181258, 0.181258, 0.0],
    [0.0,      0.181258, 0.181258, 0.0],
    [0.663564, 0.0,      0.0,      0.697495],
])
RECONSTRUCTION_TOLERANCE = 1.0e-12


def h2_eri() -> np.ndarray:
    """Convert the pair-indexed matrix to eri[p, q, r, s]."""

    eri = np.zeros((2, 2, 2, 2))
    for row, (p, q) in enumerate(PAIR_ORDER):
        for column, (r, s) in enumerate(PAIR_ORDER):
            eri[p, q, r, s] = H2_SUPERMATRIX[row, column]
    return eri


def print_matrix(name: str, matrix: np.ndarray) -> None:
    """Print a small matrix with orbital indices and aligned entries."""

    width = 12
    orbital_labels = [str(index) for index in range(matrix.shape[1])]
    print(f"  {name}")
    print(" " * 10 + "".join(f"{label:>{width}}" for label in orbital_labels))
    for row, values in enumerate(matrix):
        entries = "".join(f"{value:>{width}.6f}" for value in values)
        print(f"  orbital {row}{entries}")


def rank_one_gamma(core: np.ndarray) -> np.ndarray:
    """Recover gamma from the positive rank-one X-DF core Z = gamma gamma^T.

    The eigendecomposition first-factor route stores its scale in ``Z``. For
    this positive-semidefinite H2 example, the one nonzero eigenpair of Z
    therefore recovers gamma up to an irrelevant global sign.
    """

    eigenvalues, eigenvectors = np.linalg.eigh(core)
    index = int(np.argmax(np.abs(eigenvalues)))
    if eigenvalues[index] < -RECONSTRUCTION_TOLERANCE:
        raise ValueError("This demonstration expects a positive rank-one core.")
    gamma = np.sqrt(max(float(eigenvalues[index]), 0.0)) * eigenvectors[:, index]
    largest_component = np.argmax(np.abs(gamma))
    if gamma[largest_component] < 0.0:
        gamma *= -1.0
    return gamma


def print_leaf_data(factorization: df.DoubleFactorization) -> list[tuple[int, float]]:
    """Print the matrices and return each leaf's largest off-diagonal magnitude."""

    print("\nX-DF matrices")
    off_diagonal_sizes = []
    leaves = zip(factorization.leaf_weights, factorization.leaf_rotations,
                 factorization.leaf_cores)
    for index, (weight, rotation, core) in enumerate(leaves, start=1):
        gamma = rank_one_gamma(core)
        leaf = rotation @ np.diag(gamma) @ rotation.T
        # The sign of a first-factor leaf is arbitrary because L^t enters the
        # ERI reconstruction twice. Pick a stable display convention that
        # makes the largest-magnitude entry positive, matching the explorer.
        largest_entry = np.argmax(np.abs(leaf))
        if leaf.flat[largest_entry] < 0.0:
            gamma *= -1.0
            leaf *= -1.0
        print(f"\nLeaf {index}  |  first-factor weight = {weight:.6f}")
        print(f"  gamma^t (up to a global sign): {np.array2string(gamma, precision=6)}")
        print_matrix("L^t = U^t diag(gamma^t) (U^t)^T", leaf)
        print_matrix("U^t (orbital rotation)", rotation)
        print_matrix("Z^t (core)", core)
        off_diagonal = leaf - np.diag(np.diag(leaf))
        off_diagonal_sizes.append((index, float(np.max(np.abs(off_diagonal)))))
    return off_diagonal_sizes


def main() -> None:
    eri = h2_eri()

    # This selects a symmetric-eigendecomposition first factorization. The
    # second factorization of each leaf is performed by the API and stored in
    # leaf_rotations and leaf_cores.
    factorization = df.explicit_double_factorization(
        eri,
        threshold=1.0e-12,
        first_factorization="eigendecomposition",
        backend="numpy",
    )
    reconstructed_eri = df.reconstruct_eri(factorization)

    # Check the returned tensor entry by entry with NumPy, independently of
    # the CUDA-Q Algorithms residual computed from the factors themselves.
    difference = reconstructed_eri - eri
    max_entry_error = float(np.max(np.abs(difference)))
    reconstructed_error = float(np.linalg.norm(difference))
    frobenius_error = float(df.factorization_error(eri, factorization))
    if not (reconstructed_error < RECONSTRUCTION_TOLERANCE
            and frobenius_error < RECONSTRUCTION_TOLERANCE):
        raise ValueError(
            f"Frobenius residuals from the reconstruction ({reconstructed_error:.3e}) "
            f"and the API ({frobenius_error:.3e}) must both be below "
            f"{RECONSTRUCTION_TOLERANCE:.0e}."
        )
    off_diagonal_sizes = print_leaf_data(factorization)

    print("\nFactorization summary")
    print(f"Spatial orbitals: {factorization.num_orbitals}")
    print(f"Nonzero leaves: {factorization.num_leaves}")
    print(f"First factorization: {factorization.first_factorization}")
    print(f"Max |reconstructed ERI - input ERI|: {max_entry_error:.3e}")
    print(f"Frobenius residual: {frobenius_error:.3e}")

    print("\nAnswers")
    print(f"1. {factorization.num_leaves} nonzero leaves. In each printed leaf, "
          "L is the first-factor matrix, U rotates its orbital basis, and "
          "Z=gamma gamma^T weights the resulting diagonal products.")
    print(f"2. Yes: Frobenius residual "
          f"{frobenius_error:.3e}; maximum entry error {max_entry_error:.3e} "
          f"(requested tolerance {RECONSTRUCTION_TOLERANCE:.0e}).")
    non_diagonal = [f"leaf {index} (max |off-diagonal entry| = {size:.6f})"
                    for index, size in off_diagonal_sizes
                    if size > RECONSTRUCTION_TOLERANCE]
    if non_diagonal:
        print("3. Not already diagonal: " + "; ".join(non_diagonal) + ". "
              "In these symmetric 2x2 matrices, the off-diagonal entries are "
              "L[0,1] and L[1,0]. The other leaves are already diagonal "
              f"within {RECONSTRUCTION_TOLERANCE:.0e}.")
    else:
        print(f"3. All leaves are already diagonal within {RECONSTRUCTION_TOLERANCE:.0e}.")
    print("   The API has already found U for every leaf; U^T L U is diagonal. "
          "The printed L is shown in the original orbital basis.")


if __name__ == "__main__":
    main()
