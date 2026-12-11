"""Use the same input and time slices with the symmetric second-order formula."""

from cudaq_algorithms import trotter

from first_order_example import prepare_input
from support.exchange_model import spin_hamiltonian
from support.trotter_support import configure_trotter_target

if __name__ == "__main__":
    configure_trotter_target()
    hamiltonian = spin_hamiltonian()
    total_time, r = 2.0, 4
    evolution = trotter.Trotter(hamiltonian)
    # order=2 applies half-duration term rotations in forward and reverse order.
    second_order = evolution.kernel(
        time=total_time, steps=r, order=2, state_prep=prepare_input)
    # Request the same order and time-slice count when estimating its cost.
    resources = evolution.resources(steps=r, order=2)
    print(f"Second order: {resources.pauli_rotations} Pauli rotations for {r} time slices.")
