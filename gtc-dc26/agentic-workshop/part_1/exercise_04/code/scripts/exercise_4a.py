"""4A: change coupling or T1, simulate three gate pulses, save their noise.
Example: python scripts/exercise_4a.py --coupling 0.5 --t1-us 60 --output output/noise-c05.json
Time is in microseconds; Hamiltonians are in radians/microsecond (hbar=1).
"""
import time
import numpy as np
import cudaq
from model_support import (I, X, Z, SCHEMA, physics_args, prepare_channel,
                           extract_noise, save_json, provenance)

# Fixed device details. These are teaching assumptions, not hardware calibration.
T_PHI_US = 30.0
SINGLE_GATE_US = 0.04
CNOT_BASE_US = 0.2
SHIFT_MHZ = 0.25


def simulate_gate(gate, coupling, t1_us, intervals=32):
    duration = CNOT_BASE_US / coupling if gate == "CX" else SINGLE_GATE_US
    shift = np.pi * SHIFT_MHZ * coupling / 2
    # Intended pulse + unwanted coupling-induced shift (zero drive detuning).
    hamiltonians = {
        "H": np.pi / (2*np.sqrt(2)*duration) * (X+Z) + shift * Z,
        "X": np.pi / (2*duration) * X + shift * Z,
        "CX": np.pi / (4*duration) * np.kron(I-Z, I-X) + shift * np.kron(Z, Z),
    }
    # Entangle the gate qubit(s) with noiseless references to characterize the
    # whole operation. Only the gate qubits relax/dephase; helpers handle tensors.
    hamiltonian, dimensions, initial, collapse = prepare_channel(
        gate, hamiltonians[gate], t1_us, T_PHI_US)
    schedule = cudaq.Schedule(np.linspace(0, duration, intervals+1), ["time"])
    result = cudaq.evolve(
        hamiltonian, dimensions, schedule, initial,
        collapse_operators=collapse,
        integrator=cudaq.ScipyZvodeIntegrator(atol=1e-13, rtol=1e-12, nsteps=10000))
    # Remove the ideal gate, then extract the Pauli-error probabilities.
    # Save the full error channel too; fidelity alone does not define the noise.
    noise = extract_noise(result, gate)
    noise["duration_us"] = duration
    return noise


def run(coupling, t1_us, output):
    cudaq.set_target("dynamics")
    start = time.perf_counter()
    gates = {}
    for gate in ("H", "X", "CX"):
        gates[gate] = simulate_gate(gate, coupling, t1_us)
        check = simulate_gate(gate, coupling, t1_us, intervals=16)
        delta = max(abs(p-check["pauli_probabilities"][k])
                    for k,p in gates[gate]["pauli_probabilities"].items())
        if delta > 1e-8: raise RuntimeError("Pulse schedule-refinement check failed")
        gates[gate]["refinement_max_probability_change"] = delta
    model = dict(schema=SCHEMA, status="complete",
                 device=dict(coupling=coupling, t1_us=t1_us, tphi_us=T_PHI_US,
                             zeta0_mhz=SHIFT_MHZ, detuning_mhz=0.), gates=gates,
                 backend="CUDA-Q Dynamics", elapsed_seconds=time.perf_counter()-start,
                 noise_reduction="Pauli twirl of post-gate error channels; CX labels: control then target",
                 limitations=["Effective two-level model; no hardware fit or leakage.",
                              "Pauli reduction discards coherent errors and nonunital shifts.",
                              "Independent gate noise; ideal initialization/readout; no idle errors."],
                 provenance=provenance())
    save_json(output, model)
    print(f"Coupling = {coupling:g}; T1 = {t1_us:g} us")
    print("Gate   Average fidelity")
    for gate in gates:
        print(f"{('CNOT' if gate=='CX' else gate):<6} {100*gates[gate]['average_gate_fidelity']:.6f}%")
    print(f"Saved noise model: {output}")
    return model


if __name__ == "__main__":
    args = physics_args()
    run(args.coupling, args.t1_us, args.output)
