"""Shared simulator setup, one-qubit inputs and references for the walk exercises.

The NumPy helpers describe the system qubit alone. The CUDA-Q preparation
kernels act on that same qubit whenever a walk supplies a system register.
"""
from __future__ import annotations

import os

import cudaq
import numpy as np

TERMS = {"I": 0.50, "X": 0.75, "Y": -0.25, "Z": 1.00}
ALPHA = 2.5
TOLERANCE = 1.0e-10


def configure_target(auto_select: bool = False) -> str:
    """Use FP64; optionally retain CUDA-Q's automatically selected simulator."""
    default = cudaq.get_target().name if auto_select else "nvidia"
    name = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", default)
    if name not in ("nvidia", "nvidia-fp64", "qpp-cpu"):
        raise ValueError("Use nvidia (FP64 selected by this script) or qpp-cpu.")
    if name in ("nvidia", "nvidia-fp64"):
        cudaq.set_target("nvidia", option="fp64")
    else:
        cudaq.set_target(name)
    print(f"Target: {cudaq.get_target().name}; requested: {name}")
    print("References: independent small classical calculations; no GPU speedup claim.")
    return name


def hamiltonian() -> np.ndarray:
    """Computational basis |0>, |1>; retain the complex Y contribution."""
    return np.array([[1.5, 0.75 + 0.25j],
                     [0.75 - 0.25j, -0.5]], dtype=np.complex128)


def chebyshev(matrix: np.ndarray, order: int) -> np.ndarray:
    """Independent matrix recurrence, T_0=I and T_1=A."""
    previous = np.eye(matrix.shape[0], dtype=np.complex128)
    if order == 0:
        return previous
    current = matrix.copy()
    for _ in range(2, order + 1):
        previous, current = current, 2.0 * matrix @ current - previous
    return current


def input_vector(label: str) -> np.ndarray:
    vectors = {"0": [1, 0], "1": [0, 1], "+": [2**-0.5, 2**-0.5]}
    # The two amplitudes follow basis order |0>, |1> and use the target precision.
    return np.ascontiguousarray(vectors[label], dtype=cudaq.complex())


def safe_state(vector: np.ndarray) -> cudaq.State:
    """Load normalized amplitudes into CUDA-Q and check that both survive the copy."""
    data = np.ascontiguousarray(vector, dtype=cudaq.complex())
    if data.shape != (2,) or not np.isclose(np.vdot(data, data), 1.0):
        raise ValueError("Expected a normalized one-qubit input.")
    state = cudaq.State.from_data(data)
    np.testing.assert_allclose(np.asarray(state), data, atol=TOLERANCE, rtol=0)
    return state


@cudaq.kernel
def prepare_zero(qubits: cudaq.qview):
    # Identity operation: keep the zero-initialized system in |0>.
    rz(0.0, qubits[0])


@cudaq.kernel
def prepare_one(qubits: cudaq.qview):
    x(qubits[0])


@cudaq.kernel
def prepare_plus(qubits: cudaq.qview):
    h(qubits[0])


def preparation(label: str):
    """Select the kernel the walk will call on its system register."""
    return {"0": prepare_zero, "1": prepare_one, "+": prepare_plus}[label]


def system_kernel(state_prep):
    """Wrap a preparation callback in a standalone one-qubit circuit."""
    @cudaq.kernel
    def prepared():
        system = cudaq.qvector(1)
        state_prep(system)
    return prepared


def hamiltonian_observable():
    """Build the one-system-qubit observable from the lesson’s four Pauli terms."""
    return (0.50 * cudaq.spin.i(0) + 0.75 * cudaq.spin.x(0)
            - 0.25 * cudaq.spin.y(0) + cudaq.spin.z(0))
