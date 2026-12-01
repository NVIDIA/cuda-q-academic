"""Sample a 40-qubit even-cycle max-cut circuit with a tensor-network simulator."""
import cudaq
from support.results import save_result

cudaq.set_target("tensornet", option="fp64")
cudaq.set_random_seed(42)
qubit_count = 40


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


counts = cudaq.sample(maxcut_cycle, qubit_count, shots_count=1000)
save_result("maxcut_cycle_tensornet", {
    "backend": "tensornet", "precision": "fp64", "qubits": qubit_count,
    "circuit": "maxcut_even_cycle",
    "shots": 1000, "seed": 42, "counts": dict(counts.items()),
})
