#!/usr/bin/env python3
"""Exercise 6 — compare alpha reduction with fixed-state energy error.

The example prepares one two-qubit state in CUDA-Q, evaluates a five-term
``SpinOperator`` with ``cudaq.observe``, and removes one Hamiltonian term at a
time. It prints each coefficient magnitude, the reduction in Pauli-LCU alpha,
and the resulting energy error in the Hamiltonian's arbitrary energy units.

This deterministic example illustrates a state-dependent truncation decision,
not a C-DF calculation. C-DF is harder because changing an orbital frame
changes many coupled ERIs and mapped Hamiltonian coefficients simultaneously.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import os

import cudaq
from cudaq_algorithms import PauliLCU


def configure_target() -> str:
    """Use NVIDIA FP64 by default; permit an explicit simulator override."""

    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


@cudaq.kernel
def fixed_state(theta_0: float, theta_1: float):
    """Apply Ry(theta_0) to q0 and Ry(theta_1) to q1."""

    qubits = cudaq.qvector(2)
    ry(theta_0, qubits[0])
    ry(theta_1, qubits[1])


@dataclass(frozen=True)
class HamiltonianTerm:
    """One labeled term in the illustrative two-qubit Hamiltonian."""

    label: str
    coefficient: float
    operator: cudaq.SpinOperator


@dataclass(frozen=True)
class RemovalResult:
    """Fixed-state energy response to removing one term."""

    label: str
    coefficient_magnitude: float
    alpha_reduction: float
    error_magnitude: float


def build_terms() -> list[HamiltonianTerm]:
    """Return terms ordered from the two smallest coefficients upward."""

    return [
        HamiltonianTerm("0.1 X1", 0.1, 0.1 * cudaq.spin.x(1)),
        HamiltonianTerm("0.2 X0", 0.2, 0.2 * cudaq.spin.x(0)),
        HamiltonianTerm("0.5 Z1", 0.5, 0.5 * cudaq.spin.z(1)),
        HamiltonianTerm(
            "0.8 X0 Z1", 0.8, 0.8 * cudaq.spin.x(0) * cudaq.spin.z(1)
        ),
        HamiltonianTerm(
            "-1.0 X0 X1", -1.0, -1.0 * cudaq.spin.x(0) * cudaq.spin.x(1)
        ),
    ]


def expectation(
    hamiltonian: cudaq.SpinOperator,
    theta_0: float,
    theta_1: float,
) -> float:
    """Return an exact CUDA-Q expectation value for the fixed-state kernel."""

    return float(
        cudaq.observe(fixed_state, hamiltonian, theta_0, theta_1).expectation()
    )


def analyze_removals(
    terms: list[HamiltonianTerm],
    theta_0: float,
    theta_1: float,
) -> tuple[float, list[RemovalResult]]:
    """Evaluate the full and all leave-one-term-out Hamiltonians in CUDA-Q."""

    hamiltonian = sum(
        (term.operator for term in terms),
        cudaq.SpinOperator(),
    )
    # CUDA-Q evaluates the energy of this particular state. CUDA-Q Algorithms
    # computes alpha from the Pauli coefficients, independently of the state.
    full_energy = expectation(hamiltonian, theta_0, theta_1)
    full_alpha = PauliLCU(hamiltonian).alpha

    results = []
    for term in terms:
        truncated = hamiltonian - term.operator
        truncated_energy = expectation(truncated, theta_0, theta_1)
        absolute_error = abs(truncated_energy - full_energy)
        alpha_reduction = full_alpha - PauliLCU(truncated).alpha
        if not math.isclose(alpha_reduction, abs(term.coefficient), abs_tol=1e-12):
            raise RuntimeError("Removing one distinct Pauli word changed alpha unexpectedly.")
        results.append(
            RemovalResult(
                label=term.label,
                coefficient_magnitude=abs(term.coefficient),
                alpha_reduction=alpha_reduction,
                error_magnitude=absolute_error,
            )
        )
    return full_energy, results


def analytic_energy(theta_0: float, theta_1: float) -> float:
    """Independent product-state check of the full expectation value."""

    # On Ry(theta)|0⟩, ⟨X⟩ = sin(theta) and ⟨Z⟩ = cos(theta). For a
    # product state, each two-qubit expectation factors into single-qubit ones.
    x_0 = math.sin(theta_0)
    x_1 = math.sin(theta_1)
    z_1 = math.cos(theta_1)
    return (
        0.1 * x_1
        + 0.2 * x_0
        + 0.5 * z_1
        + 0.8 * x_0 * z_1
        - 1.0 * x_0 * x_1
    )


def print_results(full_energy: float, results: list[RemovalResult]) -> None:
    """Print measured metrics without interpreting their ranking."""

    print("Two-qubit fixed-state term-removal sensitivity")
    print(f"Target: {cudaq.get_target().name}")
    print("State: Ry(pi/2)|0> x Ry(pi/2 - 0.05)|0>")
    print(f"Full-H energy: {full_energy:.9f} (arbitrary units)")
    print("Error magnitude = |E_truncated - E_full|")
    print("Alpha reduction = PauliLCU(H).alpha - PauliLCU(H_truncated).alpha")
    print()
    print(
        f"{'removed term':<14} {'|coefficient|':>14} "
        f"{'alpha reduction':>16} {'|energy error|':>15}"
    )
    print(f"{'-' * 14} {'-' * 14} {'-' * 16} {'-' * 15}")
    for result in results:
        print(
            f"{result.label:<14} {result.coefficient_magnitude:>14.3f} "
            f"{result.alpha_reduction:>16.3f} "
            f"{result.error_magnitude:>15.9f}"
        )


def main() -> None:
    configure_target()
    theta_0 = math.pi / 2.0
    theta_1 = math.pi / 2.0 - 0.05
    full_energy, results = analyze_removals(
        build_terms(),
        theta_0,
        theta_1,
    )

    expected_energy = analytic_energy(theta_0, theta_1)
    if not math.isclose(full_energy, expected_energy, abs_tol=1.0e-10):
        raise RuntimeError("CUDA-Q and the analytic product-state check disagree.")

    errors = {result.label: result.error_magnitude for result in results}
    if not errors["0.2 X0"] > errors["0.8 X0 Z1"]:
        raise RuntimeError("The intended coefficient/error rank reversal is absent.")

    print_results(full_energy, results)

    by_label = {result.label: result for result in results}
    small, large = by_label['0.2 X0'], by_label['0.8 X0 Z1']
    print("\nAnswers")
    print("1. Pauli-LCU alpha sums absolute coefficients of distinct words. "
          "Deleting one word therefore removes exactly its coefficient magnitude.")
    print(f"2. Removing {small.label}: alpha reduction {small.alpha_reduction:.3f}, "
          f"energy error {small.error_magnitude:.6f}; removing {large.label}: "
          f"alpha reduction {large.alpha_reduction:.3f}, "
          f"energy error {large.error_magnitude:.6f}. "
          "Here the larger coefficient saves more alpha and disturbs this energy less.")


if __name__ == "__main__":
    main()
