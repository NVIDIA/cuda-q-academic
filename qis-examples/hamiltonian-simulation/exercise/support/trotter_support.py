"""Shared CUDA-Q Dynamics and CUDA-Q Algorithms helpers for Exercises 4–5."""

from __future__ import annotations

import os

import cudaq
from cudaq.dynamics import Schedule
from cudaq_algorithms import sim_utils, trotter
import numpy as np


def dynamics_reference(hamiltonian: cudaq.SpinOperator, num_qubits: int,
                       initial_state: np.ndarray, times: np.ndarray,
                       observable: cudaq.SpinOperator) -> tuple[np.ndarray, np.ndarray]:
    """Run CUDA-Q Dynamics; return one observable trajectory and final state."""
    cudaq.set_target("dynamics")
    result = cudaq.evolve(
        hamiltonian,
        {qubit: 2 for qubit in range(num_qubits)},
        Schedule(times, ["t"]),
        cudaq.State.from_data(initial_state),
        observables=[observable],
        store_intermediate_results=cudaq.IntermediateResultSave.EXPECTATION_VALUE,
        integrator=cudaq.RungeKuttaIntegrator())

    observable_values = np.asarray([
        time_result[0].expectation()
        for time_result in result.expectation_values()
    ])
    final_state = result.final_state
    if callable(final_state):
        final_state = final_state()
    if final_state is None:
        raise RuntimeError("CUDA-Q Dynamics did not return a final state.")

    return (observable_values,
            np.asarray(final_state.to_numpy(), dtype=np.complex128).reshape(-1))


def configure_trotter_target() -> str:
    """Choose the circuit simulator used by CUDA-Q Algorithms."""
    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


def product_formula_states(evolution: trotter.Trotter, initial_state: np.ndarray,
                           times: np.ndarray, steps: int,
                           order: int) -> list[np.ndarray]:
    """Simulate one Algorithms product-formula state at each total time."""
    return [sim_utils.evolve(
        evolution, initial_state, time=float(time), steps=steps, order=order)
        for time in times]
