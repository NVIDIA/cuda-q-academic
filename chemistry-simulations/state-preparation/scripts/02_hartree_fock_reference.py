#!/usr/bin/env python3
"""Compare Hartree–Fock fidelity for H₂ and stretched water."""

import os

import numpy as np
import cudaq
from cudaq_algorithms import chemistry, stateprep
from pyscf import ao2mo, fci, gto, mcscf, scf
from pyscf.fci import cistring

NUM_QUBITS = 4
NUM_ELECTRONS = 2
NUM_ORBITALS = NUM_QUBITS // 2


def configure_target() -> str:
    """Use NVIDIA FP64 by default; permit an explicit simulator override."""

    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


def h2_sto3g_model() -> tuple[cudaq.SpinOperator, float, float]:
    """Return a Jordan–Wigner H2/STO-3G Hamiltonian and classical references."""
    hydrogen = gto.M(
        atom="H 0 0 0; H 0 0 0.7414",
        basis="sto-3g",
        unit="Angstrom",
        spin=0,
        verbose=0,
    )
    # PySCF supplies the molecular orbitals, integrals and reference energies.
    mean_field = scf.RHF(hydrogen).run()
    cas = mcscf.CASCI(mean_field, NUM_ORBITALS, NUM_ELECTRONS)
    h1, core_energy = cas.get_h1eff()
    eri = ao2mo.restore(1, cas.get_h2eff(), NUM_ORBITALS)
    fci_energy, _ = fci.direct_spin1.kernel(
        h1, eri, NUM_ORBITALS, (1, 1), ecore=core_energy)
    # CUDA-Q Algorithms maps those same integrals to Pauli operators. Include
    # the scalar energy so the circuit and PySCF report comparable totals.
    hamiltonian = chemistry.qubit_hamiltonian(
        h1, eri, scalar_offset=core_energy)
    return hamiltonian, float(mean_field.e_tot), float(fci_energy)


def exact_ground_state(hamiltonian: cudaq.SpinOperator,
                       fci_energy: float) -> tuple[float, np.ndarray]:
    """Diagonalize the two-electron sector and verify the mapped spectrum."""
    matrix = np.asarray(
        hamiltonian.to_matrix({qubit: 2 for qubit in range(NUM_QUBITS)}),
        dtype=np.complex128)
    # In the Jordan–Wigner occupation basis, each set bit is an electron.
    # Restrict the matrix before diagonalizing so the reference describes H₂.
    basis = [index for index in range(1 << NUM_QUBITS)
             if index.bit_count() == NUM_ELECTRONS]
    values, vectors = np.linalg.eigh(matrix[np.ix_(basis, basis)])
    state = np.zeros(1 << NUM_QUBITS, dtype=np.complex128)
    # Embed the lowest eigenvector back into the simulator’s full register.
    state[basis] = vectors[:, 0]
    assert np.isclose(values[0], fci_energy, atol=1.0e-9)
    return float(values[0]), state


def fidelity(left: np.ndarray, right: np.ndarray) -> float:
    return float(abs(np.vdot(left, right)) ** 2)


def hf_energy(hamiltonian: cudaq.SpinOperator) -> float:
    """Evaluate the HF energy through CUDA-Q's expectation-value API."""
    return float(cudaq.observe(prepare_hf, hamiltonian).expectation())


@cudaq.kernel
def prepare_hf():
    q = cudaq.qvector(NUM_QUBITS)
    stateprep.hartree_fock(q, NUM_ELECTRONS)


def stretched_water_fci():
    """Return RHF and full-CI data for stretched H2O.

    The molecule uses a minimal STO-3G basis and O–H bonds of 1.50 Å. The
    stretched geometry makes correlation beyond a single determinant visible,
    while full configuration interaction remains inexpensive enough for this
    teaching example.
    """
    bond_length = 1.50  # Å
    half_angle = np.deg2rad(104.5 / 2)
    x = bond_length * np.sin(half_angle)
    z = bond_length * np.cos(half_angle)
    water = gto.M(
        atom=f"O 0 0 0; H {x} 0 {z}; H {-x} 0 {z}",
        basis="sto-3g",
        unit="Angstrom",
        spin=0,
        verbose=0,
    )
    mean_field = scf.RHF(water).run()
    fci_energy, fci_coefficients = fci.FCI(mean_field).kernel()

    # In canonical RHF orbitals, coefficient (0, 0) is the HF determinant.
    return (float(mean_field.e_tot), float(fci_energy), fci_coefficients,
            mean_field.mo_coeff.shape[1], water.nelec)


def qubit_ket(index: int, num_qubits: int) -> str:
    """Format a statevector index as a lesson ket, highest qubit through q0."""
    return f"|{index:0{num_qubits}b}⟩"


def spin_occupation_ket(determinant: int, num_orbitals: int) -> str:
    """Return one alpha or beta occupation ket from highest orbital through 0."""
    return f"|{determinant:0{num_orbitals}b}⟩"


def print_h2_ci_determinants(exact_state: np.ndarray) -> None:
    """Print the exact H2/STO-3G state in the occupation basis."""
    terms = sorted(
        ((abs(coefficient)**2, coefficient, index)
         for index, coefficient in enumerate(exact_state)
         if abs(coefficient) > 1.0e-10),
        reverse=True)
    print("\nCI coefficients for the H₂/STO-3G ground state")
    print(" rank | determinant | CI coefficient | weight")
    print("------+-------------+----------------+---------")
    for rank, (weight, coefficient, index) in enumerate(terms, start=1):
        print(f"{rank:5d} | {qubit_ket(index, 4):11s} | "
              f"{coefficient.real:+.6f}      | {weight:.6f}")


def print_leading_ci_determinants(ci_coefficients: np.ndarray,
                                  num_orbitals: int,
                                  electrons: tuple[int, int],
                                  count: int = 8) -> None:
    """Print leading water determinants as alpha/beta occupation kets."""
    # PySCF indexes CI coefficients by two occupation strings: the row
    # selects the alpha-spin orbitals and the column the beta-spin orbitals.
    alpha_strings = cistring.make_strings(range(num_orbitals), electrons[0])
    beta_strings = cistring.make_strings(range(num_orbitals), electrons[1])
    determinants = []
    for alpha_index, alpha_string in enumerate(alpha_strings):
        for beta_index, beta_string in enumerate(beta_strings):
            coefficient = float(ci_coefficients[alpha_index, beta_index])
            determinants.append((
                abs(coefficient)**2, coefficient, alpha_index, beta_index,
                alpha_string, beta_string))
    determinants.sort(reverse=True)

    print("\nLeading full-CI Slater determinants for stretched H₂O")
    print(" rank | α; β occupation ket | CI coefficient | weight")
    print("------+----------------------+----------------+---------")
    for rank, (weight, coefficient, _, _, alpha_string, beta_string) in enumerate(
            determinants[:count], start=1):
        alpha = spin_occupation_ket(alpha_string, num_orbitals)
        beta = spin_occupation_ket(beta_string, num_orbitals)
        print(f"{rank:5d} | {alpha}; {beta} | "
              f"{coefficient:+.6f}      | {weight:.6f}")

    hf_rank = next(
        rank for rank, (_, _, alpha_index, beta_index, _, _) in enumerate(
            determinants, start=1)
        if alpha_index == 0 and beta_index == 0)
    hf_weight = abs(ci_coefficients[0, 0])**2
    print(f"\nHF determinant: rank {hf_rank}, weight {hf_weight:.6f}.")


def main():
    target = configure_target()
    hf_state = np.asarray(cudaq.get_state(prepare_hf), dtype=np.complex128)
    h2_hamiltonian, h2_rhf_energy, h2_fci_energy = h2_sto3g_model()
    exact_energy, exact_state = exact_ground_state(
        h2_hamiltonian, h2_fci_energy)
    observed_hf_energy = hf_energy(h2_hamiltonian)
    assert np.isclose(observed_hf_energy, h2_rhf_energy, atol=1.0e-9)
    (water_hf_energy, water_exact_energy, water_ci_coefficients,
     water_num_orbitals, water_electrons) = stretched_water_fci()
    water_fidelity = float(abs(water_ci_coefficients[0, 0])**2)

    print("Hartree–Fock fidelity: two molecules")
    print(f"CUDA-Q target: {target}")
    print("\nH₂/STO-3G (four spin orbitals, Jordan–Wigner mapped)")
    print(f"HF energy:                 {observed_hf_energy: .8f} hartree")
    print(f"exact ground energy:       {exact_energy: .8f} hartree")
    print(f"HF ground-state fidelity:  {fidelity(hf_state, exact_state):.6f}")
    print_h2_ci_determinants(exact_state)

    print("\nStretched H₂O (STO-3G, O–H = 1.50 Å)")
    print(f"RHF energy:                {water_hf_energy: .8f} hartree")
    print(f"full-CI ground energy:     {water_exact_energy: .8f} hartree")
    print(f"HF ground-state fidelity:  {water_fidelity:.6f}")
    print_leading_ci_determinants(
        water_ci_coefficients, water_num_orbitals, water_electrons)
    print("\nAnswers")
    print("1. HF weight and HF–FCI gap: "
          f"H₂ {fidelity(hf_state, exact_state):.6f}, "
          f"{observed_hf_energy - exact_energy:.8f} hartree; "
          f"stretched H₂O {water_fidelity:.6f}, "
          f"{water_hf_energy - water_exact_energy:.8f} hartree.")
    print("2. Stretched H₂O has the larger HF–FCI gap and smaller HF weight. "
          "For both molecules, more than one determinant contributes. "
          "The section on correlated states explains the CI coefficients and weights.")


if __name__ == "__main__":
    main()
