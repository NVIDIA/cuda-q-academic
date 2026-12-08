#!/usr/bin/env python3
"""Compare first-order product-formula time slices with CUDA-Q Dynamics.

CUDA-Q Dynamics supplies the reference trajectory. CUDA-Q Algorithms runs the
same Hamiltonian with a first-order product formula at several time-slice counts.
One plot shows the full q1-population evolution. A second shows final-state
accuracy versus time-slice count. The terminal table compares the final states and
formats the logical resource values returned by the API.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cudaq import spin
from cudaq_algorithms import trotter
import numpy as np

from support.exchange_model import (FINAL_TIME, NUM_QUBITS, fidelity,
                                    prepared_input_state,
                                    q1_excitation_probability,
                                    spin_hamiltonian)
from support.trotter_support import (configure_trotter_target,
                                     dynamics_reference,
                                     product_formula_states)

# Change only this list after interpreting the supplied comparison. The
# Hamiltonian, input state, final time, and first-order formula stay fixed.
TIME_SLICE_COUNTS = (1, 2, 4, 8)
TIME_POINTS = 41
OUTPUT_FILE = "trotter_evolution.svg"
TIME_SLICE_ERROR_OUTPUT_FILE = "trotter_time_slice_error.svg"


@dataclass(frozen=True)
class TimeSliceResult:
    """One first-order trajectory and its final-time comparison."""

    steps: int
    populations: np.ndarray
    final_fidelity: float
    final_population_error: float
    max_population_error: float
    resources: object


def svg_points(times: np.ndarray, values: np.ndarray, left: float,
               right: float, top: float, bottom: float) -> str:
    """Convert a probability trajectory into SVG polyline coordinates."""
    return " ".join(
        f"{left + time / FINAL_TIME * (right - left):.1f},"
        f"{bottom - value * (bottom - top):.1f}"
        for time, value in zip(times, values))


def write_evolution_plot(times: np.ndarray, dynamics_population: np.ndarray,
                         results: list[TimeSliceResult]) -> Path:
    """Write the full population evolution for Dynamics and every time-slice count."""
    output_path = Path.cwd() / OUTPUT_FILE
    width, height = 920, 570
    left, right, top, bottom = 100, 865, 185, 445
    colors = ("#ff9f43", "#74b9ff", "#a29bfe", "#55efc4")
    lines = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
         f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
         'aria-labelledby="title desc">'),
        '<title id="title">Full first-order product-formula evolution</title>',
        ('<desc id="desc">The q1 excitation probability over time. A CUDA-Q '
         'Dynamics reference is compared with CUDA-Q Algorithms first-order '
         'product-formula trajectories for several time-slice counts.</desc>'),
        '<rect width="100%" height="100%" rx="18" fill="#1a1a1a"/>',
        ('<text x="460" y="42" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="25" font-weight="700" '
         'fill="#f5f5f5">First-order product formula: full evolution</text>'),
        ('<text x="460" y="72" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="15" fill="#e0e0e0">'
         'fixed: Hamiltonian, |01⟩ input, and total time; r = number of time slices; reference: CUDA-Q Dynamics</text>'),
        (f'<rect x="{left}" y="{top}" width="{right - left}" '
         f'height="{bottom - top}" fill="#242424" stroke="#76b900" stroke-width="2"/>'),
    ]
    for value in (0.0, 0.5, 1.0):
        y = bottom - value * (bottom - top)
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
         f'points="{svg_points(times, dynamics_population, left, right, top, bottom)}"/>'),
        ('<text x="100" y="128" font-family="Arial,sans-serif" font-size="15" '
         'font-weight="700" fill="#76b900">Dynamics reference</text>'),
    ])
    for index, result in enumerate(results):
        color = colors[index % len(colors)]
        legend_x = 260 + index * 145
        lines.extend([
            (f'<polyline fill="none" stroke="{color}" stroke-width="2.5" '
             f'points="{svg_points(times, result.populations, left, right, top, bottom)}"/>'),
            (f'<text x="{legend_x}" y="128" font-family="Arial,sans-serif" '
             f'font-size="15" fill="{color}">first order, r = {result.steps}</text>'),
        ])
    lines.extend([
        (f'<text x="{left}" y="{top - 12}" font-family="Arial,sans-serif" '
         'font-size="14" fill="#e0e0e0">P(q₁ = 1)</text>'),
        (f'<text x="{right}" y="{bottom + 52}" text-anchor="end" '
         'font-family="Arial,sans-serif" font-size="14" fill="#e0e0e0">time</text>'),
        ('<text x="460" y="525" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="14" fill="#e0e0e0">'
         'The terminal table reports final-state fidelity and final observable error.</text>'),
        '</svg>',
    ])
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def time_slice_plot_points(values: list[float], left: float, right: float,
                      top: float, bottom: float, y_max: float) -> str:
    """Convert one value per time-slice count into SVG polyline coordinates."""
    count = len(values)
    return " ".join(
        f"{left + index * (right - left) / (count - 1):.1f},"
        f"{bottom - value / y_max * (bottom - top):.1f}"
        for index, value in enumerate(values))


def write_time_slice_error_plot(results: list[TimeSliceResult]) -> Path:
    """Write final-state fidelity and final observable error versus time-slice count."""
    output_path = Path.cwd() / TIME_SLICE_ERROR_OUTPUT_FILE
    width, height = 1000, 520
    left_a, right_a = 95, 460
    left_b, right_b = 630, 995
    top, bottom = 170, 390
    fidelities = [result.final_fidelity for result in results]
    errors = [result.final_population_error for result in results]
    error_max = max(0.01, float(np.ceil(max(errors) * 10.0) / 10.0))
    lines = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
         f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
         'aria-labelledby="title desc">'),
        '<title id="title">First-order Trotter final-time error versus time-slice count</title>',
        ('<desc id="desc">Two panels compare first-order product-formula '
         'final states with the CUDA-Q Dynamics final state. The left panel '
         'shows final-state fidelity. The right panel shows final q1 population '
         'error. The Hamiltonian, input, and total time are fixed.</desc>'),
        '<rect width="100%" height="100%" rx="18" fill="#1a1a1a"/>',
        ('<text x="500" y="42" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="24" font-weight="700" '
         'fill="#f5f5f5">First-order Trotter: final-time accuracy versus time-slice count</text>'),
        ('<text x="500" y="72" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="15" fill="#e0e0e0">'
         'reference: CUDA-Q Dynamics; fixed: Hamiltonian, |01⟩ input, and total time</text>'),
        (f'<rect x="{left_a}" y="{top}" width="{right_a - left_a}" '
         f'height="{bottom - top}" fill="#242424" stroke="#76b900" stroke-width="2"/>'),
        (f'<rect x="{left_b}" y="{top}" width="{right_b - left_b}" '
         f'height="{bottom - top}" fill="#242424" stroke="#76b900" stroke-width="2"/>'),
        ('<text x="278" y="132" text-anchor="middle" font-family="Arial,sans-serif" '
         'font-size="18" font-weight="700" fill="#f5f5f5">final-state fidelity</text>'),
        ('<text x="812" y="132" text-anchor="middle" font-family="Arial,sans-serif" '
         'font-size="18" font-weight="700" fill="#f5f5f5">final |P(q₁) error|</text>'),
    ]
    for fraction in (0.0, 0.5, 1.0):
        y = bottom - fraction * (bottom - top)
        lines.extend([
            (f'<line x1="{left_a}" y1="{y:.1f}" x2="{right_a}" y2="{y:.1f}" '
             'stroke="#555" stroke-width="1" stroke-dasharray="4 4"/>'),
            (f'<line x1="{left_b}" y1="{y:.1f}" x2="{right_b}" y2="{y:.1f}" '
             'stroke="#555" stroke-width="1" stroke-dasharray="4 4"/>'),
            (f'<text x="{left_a - 10}" y="{y + 5:.1f}" text-anchor="end" '
             'font-family="Arial,sans-serif" font-size="12" fill="#e0e0e0">'
             f'{fraction:.1f}</text>'),
            (f'<text x="{left_b - 10}" y="{y + 5:.1f}" text-anchor="end" '
             'font-family="Arial,sans-serif" font-size="12" fill="#e0e0e0">'
             f'{fraction * error_max:.3f}</text>'),
        ])
    for index, result in enumerate(results):
        fraction = index / (len(results) - 1)
        x_a = left_a + fraction * (right_a - left_a)
        x_b = left_b + fraction * (right_b - left_b)
        lines.extend([
            (f'<text x="{x_a:.1f}" y="{bottom + 24}" text-anchor="middle" '
             'font-family="Arial,sans-serif" font-size="13" fill="#e0e0e0">'
             f'{result.steps}</text>'),
            (f'<text x="{x_b:.1f}" y="{bottom + 24}" text-anchor="middle" '
             'font-family="Arial,sans-serif" font-size="13" fill="#e0e0e0">'
             f'{result.steps}</text>'),
        ])
    lines.extend([
        (f'<polyline points="{time_slice_plot_points(fidelities, left_a, right_a, top, bottom, 1.0)}" '
         'fill="none" stroke="#76b900" stroke-width="3"/>'),
        (f'<polyline points="{time_slice_plot_points(errors, left_b, right_b, top, bottom, error_max)}" '
         'fill="none" stroke="#ff9f43" stroke-width="3"/>'),
        ('<text x="278" y="{0}" text-anchor="middle" font-family="Arial,sans-serif" '
         'font-size="14" fill="#e0e0e0">time-slice count r</text>').format(bottom + 52),
        ('<text x="812" y="{0}" text-anchor="middle" font-family="Arial,sans-serif" '
         'font-size="14" fill="#e0e0e0">time-slice count r</text>').format(bottom + 52),
        '</svg>',
    ])
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def main():
    if not TIME_SLICE_COUNTS or any(steps < 1 for steps in TIME_SLICE_COUNTS):
        raise ValueError("TIME_SLICE_COUNTS must contain positive time-slice counts.")

    times = np.linspace(0.0, FINAL_TIME, TIME_POINTS)
    hamiltonian = spin_hamiltonian()
    initial_state = prepared_input_state()
    # One Dynamics run supplies the entire reference curve and its final ket.
    try:
        dynamics_z1, dynamics_final_state = dynamics_reference(
            hamiltonian, NUM_QUBITS, initial_state, times,
            spin.z(1))
    except RuntimeError as error:
        raise RuntimeError(
            "Exercise 4 requires CUDA-Q Dynamics for its reference. "
            "Run it on a system with a CUDA-visible NVIDIA GPU.") from error

    dynamics_population = (1.0 - dynamics_z1) / 2.0
    # Switch to circuit simulation to apply the Pauli rotations in the supplied order.
    target_name = configure_trotter_target()
    evolution = trotter.Trotter(
        hamiltonian,
        ordering=trotter.TrotterOrdering.PRESERVE_INPUT)
    results = []
    for steps in TIME_SLICE_COUNTS:
        states = product_formula_states(
            evolution, initial_state, times, steps, order=1)
        populations = np.asarray([
            q1_excitation_probability(state) for state in states])
        # Fidelity uses the entire final ket. Population error tests just the q1 readout.
        final_state = states[-1]
        population_errors = np.abs(dynamics_population - populations)
        results.append(TimeSliceResult(
            steps=steps,
            populations=populations,
            final_fidelity=fidelity(dynamics_final_state, final_state),
            final_population_error=float(population_errors[-1]),
            max_population_error=float(population_errors.max()),
            resources=evolution.resources(steps=steps, order=1)))

    print("CUDA-Q Dynamics reference vs first-order CUDA-Q Algorithms Trotter")
    print(f"fixed: |01> input, total time {FINAL_TIME:.2f}; circuit target: {target_name}")
    print("Pauli terms, applied in this order within each first-order sweep:")
    for coefficient, word in zip(evolution.coefficients, evolution.words):
        print(f"  {coefficient:+.3f} {word}")
    print("\nTrajectory and final-time comparison")
    print("time slices  dt       fidelity        final |P(q1) error|  max-grid |P(q1) error|")
    for result in results:
        print(f"{result.steps:11d}  {FINAL_TIME / result.steps:7.4f}  "
              f"{result.final_fidelity:14.10f}  "
              f"{result.final_population_error:19.6e}  "
              f"{result.max_population_error:22.6e}")

    # These values come directly from evolution.resources(...). This table
    # only gives the API result readable column headings; it does not estimate
    # or recalculate any resources itself.
    print("\nCUDA-Q Algorithms resource API values (formatted)")
    print("time slices  order  Pauli terms  Pauli rotations  estimated CX  identity coefficient")
    for result in results:
        estimate = result.resources
        print(f"{estimate.steps:11d}  {estimate.order:5d}  {estimate.num_terms:11d}  "
              f"{estimate.pauli_rotations:15d}  {estimate.estimated_cx_count:12d}  "
              f"{estimate.identity_coefficient:20.1f}")

    evolution_path = write_evolution_plot(times, dynamics_population, results)
    time_slice_error_path = write_time_slice_error_plot(results)
    print("\nOpen both plots created by this exercise:")
    print(f"  {evolution_path.name} — full Dynamics/Trotter evolution")
    print(f"  {time_slice_error_path.name} — final-time error versus time-slice count")
    least = min(results, key=lambda result: result.steps)
    most = max(results, key=lambda result: result.steps)
    print("\nAnswers")
    print(f"1. From r={least.steps} to r={most.steps}, final fidelity changes "
          f"{least.final_fidelity:.8f} -> {most.final_fidelity:.8f} and "
          f"population error {least.final_population_error:.3e} -> "
          f"{most.final_population_error:.3e}. The cost is "
          f"{least.resources.pauli_rotations} -> {most.resources.pauli_rotations} "
          f"Pauli rotations and {least.resources.estimated_cx_count} -> "
          f"{most.resources.estimated_cx_count} estimated CX gates. "
          "More time slices control approximation error at higher logical cost; "
          "individual errors need not decrease monotonically.")


if __name__ == "__main__":
    main()
