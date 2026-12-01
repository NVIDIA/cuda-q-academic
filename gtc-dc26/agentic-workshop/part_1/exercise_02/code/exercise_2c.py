"""Distribute one double-precision even-cycle max-cut state vector across MPI ranks."""
import argparse

import cudaq
from support.results import save_result

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--qubits", type=int, default=30)
args = parser.parse_args()
if args.qubits < 4 or args.qubits % 2:
    parser.error("Use an even qubit count of at least 4 for a simple even cycle.")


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


cudaq.mpi.initialize()
try:
    cudaq.set_target("nvidia", option="mgpu,fp64")
    cudaq.set_random_seed(42)
    counts = cudaq.sample(maxcut_cycle, args.qubits, shots_count=1000)
    if cudaq.mpi.rank() == 0:
        save_result("maxcut_cycle_mgpu", {
            "backend": "nvidia-mgpu", "precision": "fp64", "qubits": args.qubits,
            "ranks": cudaq.mpi.num_ranks(), "circuit": "maxcut_even_cycle",
    "shots": 1000, "seed": 42,
            "counts": dict(counts.items()),
        })
finally:
    cudaq.mpi.finalize()
