"""4B: load saved gate noise and sample the same 8-qubit max-cut circuit as 2A.
Example: python scripts/exercise_4b.py --noise-model output/noise-c05.json
"""
import time
import cudaq
from model_support import algorithm_args, read_model, save_algorithm


@cudaq.kernel(disable_quantum_optimization=True)
def maxcut_cycle():
    qubits = cudaq.qvector(8)
    h(qubits[0])
    for i in range(1, 8):
        x.ctrl(qubits[0], qubits[i])
    for i in range(1, 8, 2):
        x(qubits[i])
    mz(qubits)


def run(args):
    model = read_model(args.noise_model)  # Read only: no new pulse simulation.
    cudaq.set_target(args.target)
    cudaq.set_random_seed(args.seed)
    noise = cudaq.NoiseModel()
    if not args.ideal:
        for gate in ("H", "X"):
            p = model["gates"][gate]["pauli_probabilities"]
            noise.add_all_qubit_channel(gate.lower(), cudaq.Pauli1([p[k] for k in "XYZ"]))
        p = model["gates"]["CX"]["pauli_probabilities"]
        labels = [a+b for a in "IXYZ" for b in "IXYZ"]
        # CUDA-Q 0.16 NVIDIA reverses two-qubit tensor order. Saved labels
        # always mean control then target; adapt only at the backend boundary.
        if args.target == "nvidia": labels = [label[::-1] for label in labels]
        noise.add_all_qubit_channel("x", cudaq.Pauli2([p[k] for k in labels[1:]]), num_controls=1)
    start = time.perf_counter()
    counts = cudaq.sample(maxcut_cycle, shots_count=args.shots, noise_model=noise)
    # Either alternating string cuts all eight edges. Every shot counts.
    return save_algorithm(args, model, counts, time.perf_counter()-start)


if __name__ == "__main__":
    run(algorithm_args())
