"""Fixed CPU CUDA-Q Pulse T1/readout-error demonstration. Run without edits."""
from datetime import datetime, timezone
from importlib.metadata import version
import json
import math
from pathlib import Path
import cudaq_pulse as pulse
from cudaq_pulse.quantum_systems import PhysicalQudit
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit

T1_US = 30.0
SHOTS = 2000
SEED = 2026
ERRORS = [(0., 0.), (.03, .04), (.06, .08), (.11, .14)]


# FIND ME 1 — Pulse preparation and relaxation
# Excite the qubit with a 40 ns pi pulse, then wait while the device T1 causes decay.
@pulse.kernel
def decay(q, delay_ns: int):
    d = get_drive_line(q)
    drive(d, square(40 * pulse.ns, math.pi / 40))
    if delay_ns > 0:
        wait(d, delay_ns * pulse.ns)


def exponential(t, amplitude, offset, lifetime):
    return amplitude * np.exp(-t / lifetime) + offset


def main():
    system = pulse.quantum_system(name='t1-readout', qudits={0: PhysicalQudit(
        index=0, frequency_hz=5e9, anharmonicity_hz=-2e8,
        t1_us=T1_US, t2_star_us=0., thermal_population=0.)})
    # FIND ME 2 — Compile the Pulse kernel
    # Compile against this device model; lower() below supplies the qubit and delay
    # to produce the concrete pulse program that the simulator executes.
    compiled = pulse.compile(decay, quantum_system=system)
    delays = np.linspace(0., 3*T1_US, 31)
    ideal = []
    for delay in delays:
        program = compiled.lower(system.qudits[0], int(round(delay*1000)))
        # FIND ME 3 — Simulate and read the output
        # Simulate two energy levels on the CPU, with a 1 ns integration step.
        result = pulse.simulate(program, levels=2, backend='cpu', dt_ns=1.)
        # result is a SimulationResult, not a list of measured bits or fitted T1s.
        # Here density_matrix is a 2x2 complex NumPy array: the final qubit state.
        # times_ns contains (start, end) in ns, not a sampled time trace.
        # This kernel has no readout and requests no shots, so it produces no
        # measurement outcomes. level_population(1, qudit=0) returns one float:
        # P(|1>) at the END of this delay, from the density matrix diagonal.
        # Repeating delays builds the ideal decay curve. We sample bits from
        # these probabilities with NumPy below, then apply classical readout errors.
        ideal.append(float(result.level_population(1, qudit=0)))
    ideal = np.clip(ideal, 0., 1.)
    rng = np.random.default_rng(SEED)
    # FIND ME 4 — Matched readout-error comparison
    # Reuse the same true bits and random draws; change only false-positive/negative rates.
    true_bits = rng.random((len(delays), SHOTS)) < ideal[:, None]
    flip_draws = rng.random(true_bits.shape)
    rows = []
    fig, ax = plt.subplots(figsize=(9, 5.5))
    dense = np.linspace(0., delays[-1], 300)
    ax.plot(dense, np.exp(-dense/T1_US), 'k--', label='Exact instantaneous preparation, T1 = 30 µs')
    for fp, fn in ERRORS:
        measured = np.where(true_bits, flip_draws >= fn, flip_draws < fp)
        probabilities = measured.mean(axis=1)
        # FIND ME 5 — Fit the lifetime separately from readout offsets
        # Fit amplitude, offset and T1: shifted endpoints need not imply a different lifetime.
        fit, _ = curve_fit(exponential, delays, probabilities,
                           p0=[1-fp-fn, fp, T1_US], bounds=([0., -1., .01], [2., 1., 300.]))
        row = dict(false_positive=fp, false_negative=fn, measured_probability=probabilities.tolist(),
                   amplitude=float(fit[0]), offset=float(fit[1]), fitted_t1_us=float(fit[2]),
                   difference_us=float(fit[2]-T1_US))
        rows.append(row)
        line, = ax.plot(dense, exponential(dense, *fit), label=f'{fp:.0%}/{fn:.0%} FP/FN: T1 = {fit[2]:.2f} µs')
        ax.scatter(delays, probabilities, color=line.get_color(), s=15)
        print(f'FP/FN {fp:.0%}/{fn:.0%}: fitted T1 {fit[2]:.3f} µs; difference {fit[2]-T1_US:+.3f} µs')
    ax.set(xlabel='Delay (µs)', ylabel='Measured excited-state probability',
           title='T1 decay with readout error — CUDA-Q Pulse CPU simulation')
    ax.legend(fontsize=8); ax.grid(alpha=.2); fig.tight_layout()
    output = Path(__file__).resolve().parent/'output'/('readout-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir(parents=True, exist_ok=False)
    data = dict(true_t1_us=T1_US, shots=SHOTS, seed=SEED, delay_us=delays.tolist(),
                ideal_pulse_probability=ideal.tolist(), conditions=rows,
                versions={n:version(n) for n in ['cudaq-pulse','numpy','scipy']},
                note='Finite 40 ns excitation; classical readout flips after Pulse probabilities. One fixed-seed sample, not a bias study.')
    (output/'results.json').write_text(json.dumps(data, indent=2)+'\n')
    fig.savefig(output/'readout-error.png', dpi=160); plt.close(fig)
    for name in ['results.json','readout-error.png']:
        assert (output/name).is_file()
        print('Saved:', output/name)


if __name__ == '__main__':
    main()
