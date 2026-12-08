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
    # Each qubit has dimension two. The schedule specifies the physical times to report.
    dimensions = {qubit: 2 for qubit in range(num_qubits)}
    result = cudaq.evolve(
        hamiltonian,
        dimensions,
        Schedule(times, ["t"]),
        cudaq.State.from_data(initial_state),
        observables=[observable],
        store_intermediate_results=cudaq.IntermediateResultSave.EXPECTATION_VALUE,
        integrator=cudaq.RungeKuttaIntegrator())

    # Each scheduled time has one entry for each requested observable; here there is one.
    observable_values = np.asarray([
        time_result[0].expectation()
        for time_result in result.expectation_values()
    ])
    final_state = result.final_state
    if callable(final_state):
        final_state = final_state()
    if final_state is None:
        raise RuntimeError("CUDA-Q Dynamics did not return a final state.")

    final_amplitudes = np.asarray(final_state.to_numpy(), dtype=np.complex128).reshape(-1)
    return observable_values, final_amplitudes


def configure_trotter_target() -> str:
    """Select the circuit simulator after the Dynamics run and return its target name.

    The GPU simulator defaults to double precision for comparison with the reference.
    CUDAQ_DEFAULT_SIMULATOR can select a different installed circuit simulator.
    """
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
    """Return a simulated final ket for each reporting time, starting each run at t = 0."""
    states = []
    for time in times:
        # Keep the time-slice count fixed. A run ending at time t has slice duration t / steps.
        final_state = sim_utils.evolve(
            evolution, initial_state, time=float(time), steps=steps, order=order)
        states.append(final_state)
    return states
