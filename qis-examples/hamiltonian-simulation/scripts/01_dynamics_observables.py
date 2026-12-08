#!/usr/bin/env python3
"""Use CUDA-Q Dynamics to simulate excitation transfer before Trotterizing it.

The shared model is a detuned pair of coupled qubits. Starting with one
excitation on q0, the exchange interaction transfers it toward q1 and back.
This script writes ``dynamics_trajectory.svg`` in the current directory.

Change one marked physical control at a time, predict the population-transfer
trace, and rerun. Later exercises keep these controls fixed and change only
the product-formula circuit used to approximate the same evolution.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import numpy as np
import cudaq
from cudaq import spin
from cudaq.dynamics import Schedule

# Shared physical model. Restore these defaults before the later Trotter
# comparison so it answers the same physical question.
DETUNING = 0.8
COUPLING = 1.2
PREPARED_INPUT = "01"  # Displayed in q1 q0 order: excitation initially on q0.
FINAL_TIME = 2.00
TIME_POINTS = 41
OUTPUT_FILE = "dynamics_trajectory.svg"

NUM_QUBITS = 2


def build_hamiltonian():
    """Return the detuned two-qubit XY exchange Hamiltonian.

    DETUNING sets the qubit-frequency mismatch. COUPLING sets the rate at
    which the XX+YY exchange interaction moves a single excitation.
    """
    detuning_term = DETUNING / 2 * (spin.z(0) - spin.z(1))
    exchange_term = COUPLING / 2 * (
        spin.x(0) * spin.x(1) + spin.y(0) * spin.y(1))
    return detuning_term + exchange_term


def prepare_input() -> cudaq.State:
    """Return the requested computational-basis input state."""
    if len(PREPARED_INPUT) != NUM_QUBITS:
        raise ValueError("PREPARED_INPUT must contain two bits in q1 q0 order.")
    if set(PREPARED_INPUT) - {"0", "1"}:
        raise ValueError("PREPARED_INPUT must contain only 0 and 1.")

    state = np.zeros(1 << NUM_QUBITS, dtype=np.complex128)
    state[int(PREPARED_INPUT, base=2)] = 1.0
    return cudaq.State.from_data(state)


def simulate_q1_population() -> tuple[np.ndarray, np.ndarray]:
    """Evolve with CUDA-Q Dynamics and report the q1 excitation probability."""
    # These are the physical times at which to report the population.
    times = np.linspace(0.0, FINAL_TIME, TIME_POINTS)
    result = cudaq.evolve(
        build_hamiltonian(),
        {0: 2, 1: 2},  # Two local basis states, |0⟩ and |1⟩, for each qubit.
        Schedule(times, ["t"]),
        prepare_input(),
        observables=[spin.z(1)],
        store_intermediate_results=cudaq.IntermediateResultSave.EXPECTATION_VALUE,
        integrator=cudaq.RungeKuttaIntegrator())

    # CUDA-Q groups expectations by time, then by observable. Index 0 picks Z₁.
    z1_values = np.asarray([
        time_result[0].expectation()
        for time_result in result.expectation_values()
    ])
    # In the computational basis, P(q1 = 1) = (1 - <Z1>) / 2.
    return times, (1.0 - z1_values) / 2.0


def plot_points(times: np.ndarray, probabilities: np.ndarray, left: float,
                right: float, top: float, bottom: float) -> str:
    """Map the q1 population to SVG plot coordinates."""
    x_scale = (right - left) / (times[-1] - times[0])
    return " ".join(
        f"{left + (time - times[0]) * x_scale:.1f},"
        f"{bottom - probability * (bottom - top):.1f}"
        for time, probability in zip(times, probabilities))


def write_plot(times: np.ndarray, probabilities: np.ndarray):
    """Write one readable population-transfer plot in the current directory."""
    output_path = Path.cwd() / OUTPUT_FILE
    width, height = 790, 500
    left, right, top, bottom = 100, 745, 220, 405
    formula = (
        f"H = {DETUNING / 2:g}(Z₀ − Z₁) + "
        f"{COUPLING / 2:g}(X₀X₁ + Y₀Y₁)")
    input_label = {
        "00": "no excitation",
        "01": "excitation on q₀",
        "10": "excitation on q₁",
        "11": "two excitations",
    }.get(PREPARED_INPUT, "computational-basis input")
    lines = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
         f'height="{height}" viewBox="0 0 {width} {height}" role="img" '
         'aria-labelledby="title desc">'),
        '<title id="title">CUDA-Q Dynamics excitation-transfer trajectory</title>',
        ('<desc id="desc">A direct CUDA-Q Dynamics simulation of excitation '
         'transfer. It computes the q1 Pauli-Z expectation value and plots '
         'the equivalent q1 excited-state probability over time.</desc>'),
        '<rect width="100%" height="100%" rx="18" fill="#1a1a1a"/>',
        (f'<text x="{width / 2}" y="42" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="24" font-weight="700" '
         'fill="#f5f5f5">CUDA-Q Dynamics: two-qubit excitation transfer</text>'),
        (f'<rect x="35" y="73" width="{width - 70}" height="372" rx="14" '
         'fill="#2a2a2a" stroke="#76b900" stroke-width="2"/>'),
        (f'<text x="{width / 2}" y="108" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="15" fill="#e0e0e0">'
         f'{escape(formula)}</text>'),
        (f'<text x="{width / 2}" y="136" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="14" fill="#f5f5f5">'
         f'prepared input: |{PREPARED_INPUT}⟩ ({input_label})</text>'),
        (f'<text x="{width / 2}" y="158" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="14" fill="#f5f5f5">'
         'computed: ⟨Z₁⟩    plotted: P(q₁ = 1) = (1 − ⟨Z₁⟩) / 2</text>'),
        (f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" '
         'stroke="#9e9e9e" stroke-width="1"/>'),
        (f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" '
         'stroke="#9e9e9e" stroke-width="1"/>'),
    ]
    for value in (1.0, 0.5, 0.0):
        y = bottom - value * (bottom - top)
        lines.extend([
            (f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
             'stroke="#555" stroke-width="1" stroke-dasharray="4 4"/>'),
            (f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" '
             'font-family="Arial,sans-serif" font-size="12" fill="#bdbdbd">'
             f'{value:.1f}</text>'),
        ])
    lines.extend([
        (f'<polyline fill="none" stroke="#76b900" stroke-width="3" '
         f'points="{plot_points(times, probabilities, left, right, top, bottom)}"/>'),
        (f'<line x1="{left + 32}" y1="180" x2="{left + 56}" y2="180" '
         'stroke="#76b900" stroke-width="3"/>'),
        (f'<text x="{left + 64}" y="185" font-family="Arial,sans-serif" '
         'font-size="14" fill="#e0e0e0">CUDA-Q Dynamics: reported P(q₁ = 1)</text>'),
        (f'<text x="{right}" y="427" text-anchor="end" '
         'font-family="Arial,sans-serif" font-size="12" fill="#bdbdbd">'
         f'time from 0 to {FINAL_TIME:g}</text>'),
        (f'<text x="{width / 2}" y="477" text-anchor="middle" '
         'font-family="Arial,sans-serif" font-size="13" fill="#bdbdbd">'
         'This classical GPU simulation reports the excitation-transfer trajectory.</text>'),
        '</svg>',
    ])
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote plot: {output_path}")


def print_results(times: np.ndarray, probabilities: np.ndarray):
    """Print the population trace used to build the SVG."""
    print("CUDA-Q Dynamics: detuned two-qubit exchange model")
    print(f"prepared input:          |{PREPARED_INPUT}⟩ (q1 q0 order)")
    print(f"detuning:                {DETUNING:.2f}")
    print(f"exchange coupling:       {COUPLING:.2f}")
    print(f"total time:              {FINAL_TIME:.2f}")
    print("reported observable:      P(q1 is excited)")
    print("time       P(q1 = 1)")
    for time, probability in zip(times, probabilities):
        print(f"{time:4.2f}    {probability:8.5f}")


def main():
    # On this GPU target, evolve integrates the full Hamiltonian from the input ket.
    cudaq.set_target("dynamics")
    times, probabilities = simulate_q1_population()
    print_results(times, probabilities)
    write_plot(times, probabilities)
    print("\nAnswers")
    # Exact two-level formulas explain the requested independent changes.
    # These are analytic predictions, not additional Dynamics runs.
    baseline_detuning, baseline_coupling = 0.8, 1.2
    reduced_coupling = 0.6
    baseline_frequency = np.hypot(baseline_detuning, baseline_coupling)
    reduced_frequency = np.hypot(baseline_detuning, reduced_coupling)
    print("1. Reducing coupling alone slows transfer and lowers its peak: "
          f"the analytic |01> peak changes from "
          f"{(baseline_coupling / baseline_frequency) ** 2:.3f} to "
          f"{(reduced_coupling / reduced_frequency) ** 2:.3f}; "
          f"the first peak moves from t={np.pi / (2 * baseline_frequency):.3f} "
          f"to {np.pi / (2 * reduced_frequency):.3f}.")
    print("2. With zero detuning and nonzero coupling, complete transfer is "
          "possible: the analytic peak is 1. "
          f"At the default coupling it first occurs at "
          f"t={np.pi / (2 * baseline_coupling):.3f}.")
    print("3. Yes: for the same controls, the |10> population trace is "
          "1 minus the |01> trace. They start at 1 and 0, respectively.")
    print(f"Current run: input |{PREPARED_INPUT}>, coupling={COUPLING:g}, "
          f"detuning={DETUNING:g}; sampled P(q1=1) range "
          f"{probabilities.min():.5f} to {probabilities.max():.5f}. "
          "The sampled grid need not hit an analytic peak exactly.")
    print("\nMake and test three independent predictions: reduce COUPLING to "
          "0.60, set DETUNING to 0.00, and change PREPARED_INPUT to '10'. "
          "Restore the defaults after each change and before the later Trotter "
          "comparison.")


if __name__ == "__main__":
    main()
