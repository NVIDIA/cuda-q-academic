import os
import time
import argparse

parser = argparse.ArgumentParser(description="Compare 24-qubit MPS with a state-vector reference.")
parser.add_argument("--bond", type=int, choices=[8, 16, 32, 64], default=16)
args = parser.parse_args()

# CUDA-Q reads these simulator settings when it is imported.
os.environ["CUDAQ_MPS_MAX_BOND"] = str(args.bond)
os.environ["CUDAQ_MPS_ABS_CUTOFF"] = "1e-6"
os.environ["CUDAQ_MPS_RELATIVE_CUTOFF"] = "1e-6"

import cudaq
from cudaq import spin
from support.results import save_result


@cudaq.kernel
def qaoa_chain(
    qubit_count: int,
    gammas: list[float],
    betas: list[float],
):
    qubits = cudaq.qvector(qubit_count)
    h(qubits)

    for layer in range(len(gammas)):
        for qubit in range(qubit_count - 1):
            x.ctrl(qubits[qubit], qubits[qubit + 1])
            rz(2.0 * gammas[layer], qubits[qubit + 1])
            x.ctrl(qubits[qubit], qubits[qubit + 1])

        for qubit in range(qubit_count):
            rx(2.0 * betas[layer], qubits[qubit])


qubit_count = 24
layer_count = 12

observable = 0.0
for qubit in range(qubit_count - 1):
    observable += spin.z(qubit) * spin.z(qubit + 1)

gammas = [0.16 + 0.015 * (layer % 5) for layer in range(layer_count)]
betas = [0.11 + 0.02 * ((2 * layer + 1) % 5) for layer in range(layer_count)]

cudaq.set_target("nvidia", option="fp32")
start = time.perf_counter()
reference_value = cudaq.observe(qaoa_chain, observable, qubit_count, gammas, betas).expectation()
reference_seconds = time.perf_counter() - start

cudaq.set_target("tensornet-mps", option="fp32")
start = time.perf_counter()
mps_value = cudaq.observe(
    qaoa_chain,
    observable,
    qubit_count,
    gammas,
    betas,
).expectation()
elapsed = time.perf_counter() - start
absolute_error = abs(mps_value - reference_value)
save_result("mps_accuracy", {
    "backend": "tensornet-mps", "reference_backend": "nvidia", "precision": "fp32",
    "qubits": qubit_count, "layers": layer_count, "bond_dimension": args.bond,
    "absolute_cutoff": 1e-6, "relative_cutoff": 1e-6,
    "reference_value": reference_value, "mps_value": mps_value,
    "absolute_error": absolute_error,
    "percentage_error": 100.0 * absolute_error / abs(reference_value),
    "reference_seconds": reference_seconds, "mps_seconds": elapsed,
    "timing_scope": "first completed observe call per backend, including compilation",
})
