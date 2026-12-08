"""Exercise 4: compare two energy distributions using measured walk moments.

CUDA-Q executes the moment circuits. The eight known energies provide an
independent classical reference for the figure and the measured statistics.
"""
from __future__ import annotations

import time

import cudaq
import numpy as np
from cudaq_algorithms import PauliLCU, Walk

from walk_support import TOLERANCE, configure_target


# Pauli-word position is the qubit index: "ZII" means Z on qubit 0.
HAMILTONIANS = {
    "A": {"ZII": 1.0, "IZI": 0.8, "IIZ": 0.6, "ZZZ": 0.3},
    "B": {"ZII": 1.0, "IZI": 0.8, "ZZI": 0.6, "IIZ": 0.3},
}


@cudaq.kernel
def prepare_plus(qubits: cudaq.qview):
    # Three Hadamards prepare |+++>: equal weight on all eight basis states.
    for q in range(3):
        h(qubits[q])


def reference_energies(name: str) -> np.ndarray:
    """Classical reference: Z_j has eigenvalue +1 on bit 0 and -1 on bit 1.

    These Hamiltonians are diagonal. No eigensolver or quantum simulation
    is needed to compute the energy of each basis state |q2 q1 q0>.
    """
    # Index 1 represents |001>, so it flips z0 and leaves z1 and z2 positive.
    basis = np.arange(8)
    z0 = 1 - 2 * (basis & 1)
    z1 = 1 - 2 * ((basis >> 1) & 1)
    z2 = 1 - 2 * ((basis >> 2) & 1)
    if name == "A":
        return z0 + 0.8 * z1 + 0.6 * z2 + 0.3 * z0 * z1 * z2
    if name == "B":
        return z0 + 0.8 * z1 + 0.6 * z0 * z1 + 0.3 * z2
    raise ValueError("Choose Hamiltonian A or B.")


def main() -> None:
    start = time.perf_counter()
    configure_target(auto_select=True)
    print("Input: |+++>; every energy in the reference figure has weight 1/8.")
    print("Core run: exact simulator expectations, not finite-shot estimates.")

    for name, terms in HAMILTONIANS.items():
        # 1. Encode H/alpha and measure <T_k(H/alpha)> for k = 0, 1, 2, 3.
        encoding = PauliLCU(terms)
        walk = Walk(encoding)
        alpha = encoding.alpha
        # The callback prepares the system qubits. The library constructs and
        # executes the moment circuits and accounts for its walk sign convention.
        # None selects the callback instead of supplying a statevector.
        mu = np.array(walk.moments(None, 4, state_prep=prepare_plus))

        # 2. Convert Chebyshev moments into ordinary energy moments.
        # Invert T₂(x) = 2x² − 1 and T₃(x) = 4x³ − 3x, with x = E/alpha.
        mean = alpha * mu[1]
        mean_square = alpha**2 * (1 + mu[2]) / 2
        mean_cube = alpha**3 * (mu[3] + 3 * mu[1]) / 4
        variance = mean_square - mean**2
        third_central = mean_cube - 3 * mean * mean_square + 2 * mean**3
        # Both examples have positive variance. Skewness is undefined at zero.
        skewness = third_central / variance**1.5

        # 3. Independently check the quantum results against the plotted data.
        energies = reference_energies(name)
        scaled = energies / alpha
        expected_mu = np.array([
            1.0,
            np.mean(scaled),
            np.mean(2 * scaled**2 - 1),
            np.mean(4 * scaled**3 - 3 * scaled),
        ])
        direct_mean = np.mean(energies)  # Uniform weights, each 1/8.
        centered = energies - direct_mean
        direct_variance = np.mean(centered**2)
        direct_skewness = np.mean(centered**3) / direct_variance**1.5
        np.testing.assert_allclose(mu, expected_mu, atol=TOLERANCE, rtol=0)
        np.testing.assert_allclose(
            [mean, variance, skewness],
            [direct_mean, direct_variance, direct_skewness],
            atol=TOLERANCE, rtol=0,
        )

        print(f"\nHamiltonian {name}: {terms}; alpha = {alpha:.1f}")
        print("  Reference energies:", np.round(np.sort(energies), 3))
        print("                    CUDA-Q      Figure reference")
        for order in range(4):
            print(f"  mu_{order}          {mu[order]:10.6f}    {expected_mu[order]:10.6f}")
        for label, measured, reference in zip(
            ("Mean", "Variance", "Skewness"),
            (mean, variance, skewness),
            (direct_mean, direct_variance, direct_skewness),
        ):
            print(f"  {label:12s}  {measured:10.6f}    {reference:10.6f}")

    print("\nSame mean and variance; the third moment distinguishes these shapes.")
    print(f"Checks passed; elapsed {time.perf_counter()-start:.2f} s.")


if __name__ == "__main__":
    main()
