"""Time an even-cycle max-cut circuit on one GPU with double precision."""
import argparse
import statistics
import time

import cudaq
from support.results import save_result

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--qubits", type=int, default=4)
parser.add_argument("--draw", action="store_true", help="Print the circuit before timing.")
args = parser.parse_args()
if args.qubits < 4 or args.qubits % 2:
    parser.error("Use an even qubit count of at least 4 for a simple even cycle.")
# FIND ME 1: Select the GPU target.
cudaq.set_target("nvidia", option="fp64")
cudaq.set_random_seed(42)
shots_count = 1000


# FIND ME 2: Define the quantum kernel and allocate its qubits.
@cudaq.kernel
def maxcut_cycle(qubit_count: int):
    qubits = cudaq.qvector(qubit_count)
    h(qubits[0])
    # Fan out from q0 exactly as in the supplied circuit diagram.
    for i in range(1, qubit_count):
        x.ctrl(qubits[0], qubits[i])
    # Flip odd-indexed qubits: the two outcomes alternate around the cycle.
    for i in range(1, qubit_count, 2):
        x(qubits[i])
    mz(qubits)


if args.draw:
    print(cudaq.draw(maxcut_cycle, args.qubits))

# FIND ME 3: Run the kernel with cudaq.sample to collect measurement counts.
# Warm up before timing; sample returns completed measurement counts.
cudaq.sample(maxcut_cycle, args.qubits, shots_count=shots_count)
times = []
for repeat in range(3):
    start = time.perf_counter()
    counts = cudaq.sample(maxcut_cycle, args.qubits, shots_count=shots_count)
    times.append(time.perf_counter() - start)

save_result("maxcut_cycle_gpu", {
    "backend": "nvidia", "precision": "fp64", "qubits": args.qubits,
    "circuit": "maxcut_even_cycle",
    "shots": shots_count, "seed": 42, "warmups": 1,
    "sample_seconds": times, "median_seconds": statistics.median(times),
    "counts": dict(counts.items()),
})
