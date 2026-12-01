"""Run the 64-qubit MPS case without a state-vector reference."""
import os
import time

os.environ["CUDAQ_MPS_MAX_BOND"] = "16"
os.environ["CUDAQ_MPS_ABS_CUTOFF"] = "1e-6"
os.environ["CUDAQ_MPS_RELATIVE_CUTOFF"] = "1e-6"

import cudaq
from cudaq import spin
from support.results import save_result


@cudaq.kernel
def qaoa_chain(qubit_count: int, gammas: list[float], betas: list[float]):
    qubits = cudaq.qvector(qubit_count)
    h(qubits)
    for layer in range(len(gammas)):
        for qubit in range(qubit_count - 1):
            x.ctrl(qubits[qubit], qubits[qubit + 1])
            rz(2.0 * gammas[layer], qubits[qubit + 1])
            x.ctrl(qubits[qubit], qubits[qubit + 1])
        for qubit in range(qubit_count):
            rx(2.0 * betas[layer], qubits[qubit])


qubit_count = 64
layer_count = 12
observable = 0.0
for qubit in range(qubit_count - 1):
    observable += spin.z(qubit) * spin.z(qubit + 1)
gammas = [0.16 + 0.015 * (layer % 5) for layer in range(layer_count)]
betas = [0.11 + 0.02 * ((2 * layer + 1) % 5) for layer in range(layer_count)]

cudaq.set_target("tensornet-mps", option="fp32")
start = time.perf_counter()
value = cudaq.observe(qaoa_chain, observable, qubit_count, gammas, betas).expectation()
elapsed = time.perf_counter() - start
save_result("mps_large", {
    "backend": "tensornet-mps", "precision": "fp32", "qubits": qubit_count,
    "layers": layer_count, "bond_dimension": 16,
    "absolute_cutoff": 1e-6, "relative_cutoff": 1e-6,
    "mps_value": value, "mps_seconds": elapsed,
    "reference_value": None, "percentage_error": None,
    "timing_scope": "first completed observe call, including compilation",
})
