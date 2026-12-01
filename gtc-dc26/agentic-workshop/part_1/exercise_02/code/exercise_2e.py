"""Compare ideal and explicit bit-flip-noise samples of a four-qubit even-cycle max-cut circuit."""
import cudaq
from support.results import save_result

cudaq.set_target("nvidia")
cudaq.set_random_seed(42)
qubit_count = 4
shots_count = 1000
flip_q1 = 0.25
flip_q3 = 0.10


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


ideal = cudaq.sample(maxcut_cycle, qubit_count, shots_count=shots_count)
noise = cudaq.NoiseModel()
# First standalone X: qubit 1. Second standalone X: qubit 3.
noise.add_channel("x", [1], cudaq.BitFlipChannel(flip_q1))
noise.add_channel("x", [3], cudaq.BitFlipChannel(flip_q3))
noisy = cudaq.sample(maxcut_cycle, qubit_count, shots_count=shots_count, noise_model=noise)
save_result("maxcut_cycle_noise", {
    "backend": "nvidia", "precision": "fp32", "qubits": qubit_count,
    "circuit": "maxcut_even_cycle",
    "shots": shots_count, "seed": 42, "noise_type": "bit_flip",
    "bit_flip_probabilities": {"1": flip_q1, "3": flip_q3},
    "ideal_counts": dict(ideal.items()), "noisy_counts": dict(noisy.items()),
})
