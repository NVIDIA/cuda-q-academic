#!/usr/bin/env python3
"""Compare first- and second-order formulas on a transverse-field Ising pair.

CUDA-Q Dynamics supplies the reference for H = Z0 Z1 + X0 + X1 from |++>.
CUDA-Q Algorithms simulates the same Hamiltonian with first- and symmetric
second-order formulas. Solid curves are first order; dotted curves are second
order. The final table makes equal-resource comparisons explicit.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cudaq import spin
from cudaq_algorithms import trotter
import numpy as np

from support.exchange_model import fidelity
from support.ising_model import (FINAL_TIME, NUM_QUBITS, prepared_input_state,
                                 spin_hamiltonian, zz_correlation)
from support.trotter_support import (configure_trotter_target,
                                     dynamics_reference,
                                     product_formula_states)

# Change only these matched time-slice counts after interpreting the supplied
# comparison. The Ising Hamiltonian, |++> input, total time, and observable
# remain fixed.
TIME_SLICE_COUNTS = (1, 2, 4, 8)
FORMULA_ORDERS = (1, 2)
TIME_POINTS = 41
OUTPUT_FILE = "advanced_product_formula_evolution.svg"


@dataclass(frozen=True)
class FormulaResult:
    """One CUDA-Q Algorithms formula at one time-slice count."""

    order: int
    steps: int
    correlations: np.ndarray
    final_fidelity: float
    final_correlation_error: float
    resources: object


def formula_name(order: int) -> str:
    """Use student-facing names for the two built-in formulas."""
    return {1: "first order", 2: "symmetric second order"}[order]


def svg_points(times: np.ndarray, values: np.ndarray, left: float,
               right: float, top: float, bottom: float) -> str:
    """Convert a correlation trajectory with range [-1, 1] into SVG points."""
    return " ".join(
        f"{left + time / FINAL_TIME * (right - left):.1f},"
        f"{bottom - (value + 1.0) / 2.0 * (bottom - top):.1f}"
        for time, value in zip(times, values))


def write_comparison_plot(times: np.ndarray, dynamics_correlation: np.ndarray,
                          results: list[FormulaResult]) -> Path:
    """Write solid first-order and dotted second-order correlation curves."""
    output_path = Path.cwd() / OUTPUT_FILE
    width, height = 980, 600
    left, right, top, bottom = 100, 925, 205, 470
    colors = ("#ff9f43", "#74b9ff", "#a29bfe", "#55efc4")
    color_for_steps = {
        steps: colors[index % len(colors)]
        for index, steps in enumerate(TIME_SLICE_COUNTS)
    }
    lines = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
         f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
         'aria-labelledby="title desc">'),
        '<title id="title">First- and second-order Ising evolution</title>',
        ('<desc id="desc">The Z0 Z1 correlation over time for the two-qubit '
         'transverse-field Ising model. CUDA-Q Dynamics is the reference. '
         'Solid lines are first-order CUDA-Q Algorithms product-formula '
         'trajectories; dotted lines are symmetric second-order trajectories '
         'using the same time-slice counts.</desc>'),
        '<rect width="100%" height="100%" rx="18" fill="#1a1a1a"/>',
        ('<text x="490" y="42" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="24" font-weight="700" '
         'fill="#f5f5f5">Same cost, different product formulas</text>'),
        ('<text x="490" y="72" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="15" fill="#e0e0e0">'
         'H = Z₀Z₁ + X₀ + X₁; input = |++⟩; colour = time-slice count r; solid = first order; dotted = second order</text>'),
        (f'<rect x="{left}" y="{top}" width="{right - left}" '
         f'height="{bottom - top}" fill="#242424" stroke="#76b900" stroke-width="2"/>'),
    ]
    for value in (-1.0, 0.0, 1.0):
        y = bottom - (value + 1.0) / 2.0 * (bottom - top)
        lines.extend([
            (f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
             'stroke="#555" stroke-width="1" stroke-dasharray="4 4"/>'),
            (f'<text x="{left - 12}" y="{y + 5:.1f}" text-anchor="end" '
             'font-family="Arial,sans-serif" font-size="13" fill="#e0e0e0">'
             f'{value:.1f}</text>'),
        ])
    for fraction in (0.0, 0.5, 1.0):
        x = left + fraction * (right - left)
        lines.extend([
            (f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" '
             'stroke="#555" stroke-width="1" stroke-dasharray="4 4"/>'),
            (f'<text x="{x:.1f}" y="{bottom + 24}" text-anchor="middle" '
             'font-family="Arial,sans-serif" font-size="13" fill="#e0e0e0">'
             f'{fraction * FINAL_TIME:.1f}</text>'),
        ])
    lines.extend([
        (f'<polyline fill="none" stroke="#76b900" stroke-width="4" '
         f'points="{svg_points(times, dynamics_correlation, left, right, top, bottom)}"/>'),
        ('<text x="100" y="120" font-family="Arial,sans-serif" font-size="15" '
         'font-weight="700" fill="#76b900">Dynamics reference</text>'),
        ('<line x1="100" y1="150" x2="135" y2="150" stroke="#e0e0e0" stroke-width="3"/>'),
        ('<text x="145" y="155" font-family="Arial,sans-serif" font-size="14" '
         'fill="#e0e0e0">first order</text>'),
        ('<line x1="260" y1="150" x2="295" y2="150" stroke="#e0e0e0" '
         'stroke-width="3" stroke-dasharray="8 5"/>'),
        ('<text x="305" y="155" font-family="Arial,sans-serif" font-size="14" '
         'fill="#e0e0e0">symmetric second order</text>'),
    ])
    for index, steps in enumerate(TIME_SLICE_COUNTS):
        color = color_for_steps[steps]
        x = 540 + index * 95
        lines.extend([
            (f'<line x1="{x}" y1="150" x2="{x + 22}" y2="150" '
             f'stroke="{color}" stroke-width="4"/>'),
            (f'<text x="{x + 29}" y="155" font-family="Arial,sans-serif" '
             f'font-size="14" fill="{color}">r = {steps}</text>'),
        ])
    for result in results:
        style = '' if result.order == 1 else ' stroke-dasharray="8 5"'
        lines.append(
            (f'<polyline fill="none" stroke="{color_for_steps[result.steps]}" '
             f'stroke-width="2.5"{style} '
             f'points="{svg_points(times, result.correlations, left, right, top, bottom)}"/>'))
    lines.extend([
        (f'<text x="{left}" y="{top - 12}" font-family="Arial,sans-serif" '
         'font-size="14" fill="#e0e0e0">⟨Z₀Z₁⟩</text>'),
        (f'<text x="{right}" y="{bottom + 52}" text-anchor="end" '
         'font-family="Arial,sans-serif" font-size="14" fill="#e0e0e0">time</text>'),
        ('<text x="490" y="555" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="14" fill="#e0e0e0">'
         'Use the table to compare pairs with the same rotations and estimated CX count.</text>'),
        '</svg>',
    ])
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def main():
    times = np.linspace(0.0, FINAL_TIME, TIME_POINTS)
    hamiltonian = spin_hamiltonian()
    initial_state = prepared_input_state()
    # Both orders share this reference trajectory for ⟨Z₀Z₁⟩ and its final state.
    try:
        dynamics_correlation, dynamics_final_state = dynamics_reference(
            hamiltonian, NUM_QUBITS, initial_state, times,
            spin.z(0) * spin.z(1))
    except RuntimeError as error:
        raise RuntimeError(
            "Exercise 5 requires CUDA-Q Dynamics for its reference. "
            "Run it on a system with a CUDA-visible NVIDIA GPU.") from error

    # Switch from the differential-equation solver to the circuit simulator.
    target_name = configure_trotter_target()
    evolution = trotter.Trotter(
        hamiltonian,
        ordering=trotter.TrotterOrdering.PRESERVE_INPUT)
    results = []
    for steps in TIME_SLICE_COUNTS:
        for order in FORMULA_ORDERS:
            states = product_formula_states(
                evolution, initial_state, times, steps, order)
            correlations = np.asarray([zz_correlation(state) for state in states])
            results.append(FormulaResult(
                order=order,
                steps=steps,
                correlations=correlations,
                final_fidelity=fidelity(dynamics_final_state, states[-1]),
                final_correlation_error=abs(
                    dynamics_correlation[-1] - correlations[-1]),
                resources=evolution.resources(steps=steps, order=order)))

    print("CUDA-Q Dynamics reference vs CUDA-Q Algorithms product formulas")
    print("fixed: H = Z0 Z1 + X0 + X1, |++> input, total time 1.00; "
          f"circuit target: {target_name}")
    print("Pauli terms, applied in this order within each first-order sweep:")
    for coefficient, word in zip(evolution.coefficients, evolution.words):
        print(f"  {coefficient:+.3f} {word}")
    print("\nFinal-time accuracy and formatted resource API values")
    print("formula                  time slices  fidelity        |<Z0Z1>_error|  terms  rotations  estimated_CX  identity")
    for result in results:
        estimate = result.resources
        print(f"{formula_name(result.order):23s} {result.steps:11d}  "
              f"{result.final_fidelity:14.10f}  {result.final_correlation_error:15.6e}  "
              f"{estimate.num_terms:5d}  {estimate.pauli_rotations:9d}  "
              f"{estimate.estimated_cx_count:12d}  {estimate.identity_coefficient:8.1f}")

    output_path = write_comparison_plot(times, dynamics_correlation, results)
    print(f"\nWrote {output_path.name}")
    print("\nAnswers")
    # A symmetric step sweeps through the terms twice. Compare r such steps
    # with 2r first-order steps and check their actual resource estimates.
    pairs = []
    for second in results:
        if second.order != 2:
            continue
        for first in results:
            if first.order != 1 or first.steps != 2 * second.steps:
                continue
            same_cost = (first.resources.pauli_rotations == second.resources.pauli_rotations
                         and first.resources.estimated_cx_count == second.resources.estimated_cx_count)
            more_accurate = (second.final_fidelity > first.final_fidelity
                             and second.final_correlation_error < first.final_correlation_error)
            if same_cost and more_accurate:
                pairs.append((second, first))
    # The lesson asks for two pairs at the supplied benchmark settings.
    default_benchmark = (TIME_SLICE_COUNTS == (1, 2, 4, 8)
                         and FORMULA_ORDERS == (1, 2)
                         and FINAL_TIME == 1.0 and TIME_POINTS == 41)
    if default_benchmark and len(pairs) < 2:
        raise RuntimeError(
            f"Expected at least two qualifying equal-resource pairs for the "
            f"default Ising benchmark, found {len(pairs)}. Check the fidelity, "
            "correlation errors and resource counts above.")
    print(f"1. Found {len(pairs)} qualifying equal-resource pair(s) "
          "in this run; showing up to two:")
    for second, first in pairs[:2]:
        print(f"   Second order r={second.steps} vs first order r={first.steps}: "
              f"fidelity {second.final_fidelity:.8f} > {first.final_fidelity:.8f}; "
              f"correlation error {second.final_correlation_error:.3e} < "
              f"{first.final_correlation_error:.3e}; each uses "
              f"{second.resources.pauli_rotations} rotations and "
              f"{second.resources.estimated_cx_count} estimated CX gates.")
    if len(pairs) < 2:
        print("   These settings do not supply two qualifying pairs; "
              "restore the supplied time-slice counts to test the lesson question.")
    print("   This comparison is specific to this Ising benchmark, input, "
          "time, metrics, and reported logical resources.")


if __name__ == "__main__":
    main()
