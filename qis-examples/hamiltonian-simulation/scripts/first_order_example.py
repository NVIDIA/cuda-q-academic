"""Construct a first-order circuit for the two-site exchange model."""

import cudaq
from cudaq_algorithms import trotter

from support.exchange_model import spin_hamiltonian
from support.trotter_support import configure_trotter_target


@cudaq.kernel
def prepare_input(q: cudaq.qview):
    # With kets written |q1 q0⟩, flipping q0 prepares |01⟩.
    x(q[0])


if __name__ == "__main__":
    configure_trotter_target()
    hamiltonian = spin_hamiltonian()
    total_time, r = 2.0, 4
    evolution = trotter.Trotter(hamiltonian)
    # kernel() builds a callable circuit. Its r time slices each span total_time / r.
    circuit = evolution.kernel(
        time=total_time, steps=r, order=1, state_prep=prepare_input)
    # Count operations in the evolution circuit without running it.
    resources = evolution.resources(steps=r, order=1)
    print(f"First order: {resources.pauli_rotations} Pauli rotations for {r} time slices.")
