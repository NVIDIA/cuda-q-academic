#!/usr/bin/env python3
"""Compare UCCSD and UpCCGSD in a small H2O active-space VQE.

The model is stretched H2O/STO-3G with the oxygen 1s orbital frozen and a
CAS(2e, 3o) active space. It is small enough to construct an exact FCI
reference state, so the exercise can report fidelity and CI coefficients.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import cudaq
import numpy as np
from cudaq_algorithms import chemistry, stateprep
from pyscf import ao2mo, fci, gto, mcscf, scf

NUM_ELECTRONS = 2
NUM_ORBITALS = 3
NUM_QUBITS = 2 * NUM_ORBITALS
RNG = np.random.default_rng(17)
MAX_EVALUATIONS = int(os.environ.get("VQE_MAXITER", "300"))


def configure_target() -> str:
    """Use NVIDIA FP64 by default; permit an explicit simulator override."""

    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


@dataclass
class Candidate:
    label: str
    state: np.ndarray
    energy: float
    fidelity: float


def water_active_space() -> tuple[cudaq.SpinOperator, float, np.ndarray]:
    """Return a CUDA-Q Hamiltonian and FCI reference for stretched H2O."""
    bond_length = 1.50  # angstrom
    half_angle = np.deg2rad(104.5 / 2)
    x = bond_length * np.sin(half_angle)
    z = bond_length * np.cos(half_angle)
    molecule = gto.M(
        atom=f"O 0 0 0; H {x} 0 {z}; H {-x} 0 {z}",
        basis="sto-3g", unit="Angstrom", verbose=0)
    mean_field = scf.RHF(molecule).run()
    # PySCF keeps two electrons in three active orbitals. The effective
    # one-body matrix and scalar energy include the frozen-core contribution.
    cas = mcscf.CASCI(mean_field, NUM_ORBITALS, NUM_ELECTRONS)
    h1, core_energy = cas.get_h1eff()
    eri = ao2mo.restore(1, cas.get_h2eff(), NUM_ORBITALS)
    fci_energy, _ = fci.direct_spin1.kernel(
        h1, eri, NUM_ORBITALS, (1, 1), ecore=core_energy)

    # CUDA-Q Algorithms spin-expands these spatial-orbital integrals and
    # applies the Jordan–Wigner transformation to produce a SpinOperator.
    hamiltonian = chemistry.qubit_hamiltonian(
        h1, eri, scalar_offset=core_energy)

    dimension = 1 << NUM_QUBITS
    matrix = np.asarray(
        hamiltonian.to_matrix({qubit: 2 for qubit in range(NUM_QUBITS)}),
        dtype=complex)
    basis = [state for state in range(dimension)
             if state.bit_count() == NUM_ELECTRONS]
    values, vectors = np.linalg.eigh(matrix[np.ix_(basis, basis)])
    exact_state = np.zeros(dimension, dtype=complex)
    exact_state[basis] = vectors[:, 0]
    # Fix the arbitrary FCI global phase to match the positive HF coefficient.
    if exact_state[(1 << NUM_ELECTRONS) - 1].real < 0:
        exact_state *= -1
    assert np.isclose(values[0], fci_energy, atol=1.0e-9)
    return hamiltonian, float(fci_energy), exact_state


@cudaq.kernel
def prepare_variable_ucc(parameters: list[float],
                         pauli_words: list[list[cudaq.pauli_word]],
                         coefficients: list[list[float]]):
    """Prepare HF followed by one parameterized product from an operator pool."""
    qubits = cudaq.qvector(NUM_QUBITS)
    stateprep.hartree_fock(qubits, NUM_ELECTRONS)
    stateprep.fixed_parameter_ucc(qubits, parameters, pauli_words, coefficients)


@cudaq.kernel
def prepare_hf():
    """Prepare the reference without sending empty lists through a factory."""

    qubits = cudaq.qvector(NUM_QUBITS)
    stateprep.hartree_fock(qubits, NUM_ELECTRONS)


def state_energy(parameters: np.ndarray, pauli_words, coefficients,
                 hamiltonian: cudaq.SpinOperator) -> float:
    """Evaluate a trial energy with CUDA-Q's expectation-value API."""
    result = cudaq.observe(prepare_variable_ucc, hamiltonian,
                           parameters.tolist(), pauli_words, coefficients)
    return float(result.expectation())


def state_fidelity(state: np.ndarray, exact_state: np.ndarray) -> float:
    return float(abs(np.vdot(exact_state, state)) ** 2)


def optimize(initial: np.ndarray, pauli_words, coefficients,
             hamiltonian: cudaq.SpinOperator) -> tuple[np.ndarray, int]:
    """Run CUDA-Q expectation-value VQE with the configured COBYLA budget."""
    optimizer = cudaq.optimizers.COBYLA()
    optimizer.initial_parameters = initial.tolist()
    optimizer.max_iterations = MAX_EVALUATIONS
    evaluations = 0

    # COBYLA runs classically. Each evaluation sends one set of angles to
    # the CUDA-Q circuit and returns its measured energy to the optimizer.
    def objective(parameters: list[float]) -> float:
        nonlocal evaluations
        evaluations += 1
        return state_energy(np.asarray(parameters), pauli_words, coefficients,
                            hamiltonian)

    _, parameters = optimizer.optimize(len(initial), objective)
    return np.asarray(parameters), evaluations


def qubit_ket(index: int) -> str:
    """Format a statevector index as a lesson ket, highest qubit through q0."""
    return f"|{index:0{NUM_QUBITS}b}⟩"


def candidate_kernel(parameters: np.ndarray, pauli_words, coefficients):
    """Build an entry kernel around CUDA-Q Algorithms' fixed-UCC factory."""
    state_prep = stateprep.hartree_fock_ucc_kernel(
        NUM_QUBITS, parameters.tolist(), pauli_words, coefficients,
        num_electrons=NUM_ELECTRONS)

    @cudaq.kernel
    def prepare_candidate():
        qubits = cudaq.qvector(NUM_QUBITS)
        state_prep(qubits)

    return prepare_candidate


def candidate(label: str, parameters: np.ndarray, pauli_words, coefficients,
              hamiltonian: cudaq.SpinOperator, exact_state: np.ndarray) -> Candidate:
    kernel = (prepare_hf if parameters.size == 0 else
              candidate_kernel(parameters, pauli_words, coefficients))
    # Reading the simulated amplitudes also lets us compare to the exact
    # active-space state. VQE itself only uses the energy from observe.
    state = np.asarray(cudaq.get_state(kernel), dtype=np.complex128)
    energy = float(cudaq.observe(kernel, hamiltonian).expectation())
    return Candidate(label, state, energy, state_fidelity(state, exact_state))


def print_summary(candidates: list[Candidate], fci_energy: float) -> None:
    print("\nEnergy and overlap summary (Eh = hartree)")
    print(" candidate                  | energy (Eh)   | error (Eh)  | fidelity")
    print("----------------------------+---------------+-------------+----------")
    for item in candidates:
        error_hartree = item.energy - fci_energy
        print(f" {item.label:26s} | {item.energy: .8f} | "
              f"{error_hartree: .8f} | {item.fidelity:.6f}")


def print_coefficients(candidates: list[Candidate], exact_state: np.ndarray) -> None:
    coefficient_width = max(
        len("FCI exact"), *(len(item.label) for item in candidates))
    # Include determinants present in any trial, then order them by their
    # amplitude in the exact state so every column uses the same rows.
    states = [exact_state, *(item.state for item in candidates)]
    visible_indices = {index for state in states
                       for index, amplitude in enumerate(state)
                       if abs(amplitude) > 1.0e-3}
    support = sorted(visible_indices, key=lambda i: abs(exact_state[i]),
                     reverse=True)[:8]
    print("\nLeading wavefunction coefficients")
    header = (f" {'determinant':11s} | {'FCI exact':>{coefficient_width}s} "
              + " ".join(f"| {item.label:>{coefficient_width}s}"
                          for item in candidates))
    print(header)
    print("-" * len(header))
    for index in support:
        row = (f" {qubit_ket(index):11s} | "
               f"{exact_state[index].real:>{coefficient_width}.6f} ")
        row += " ".join(
            f"| {item.state[index].real:>{coefficient_width}.6f}"
            for item in candidates)
        print(row)


def print_answers(candidates: list[Candidate]) -> None:
    """Answer the three lesson questions using this run's actual candidates."""
    print("\nAnswers")
    print("1. Largest non-HF determinant weights (up to three per candidate, "
          "weight > 1e-6; kets ordered q5...q0):")
    hf_index = (1 << NUM_ELECTRONS) - 1
    for item in candidates[1:]:
        weights = np.abs(item.state) ** 2
        indices = [int(index) for index in np.argsort(weights)[::-1]
                   if index != hf_index and weights[index] > 1.0e-6][:3]
        entries = ", ".join(
            f"{qubit_ket(index)} {weights[index]:.6f}" for index in indices)
        print(f"   {item.label}: {entries or 'none above threshold'}.")
    print("2. Energy changes (negative means lower energy):")
    for initial, optimized in ((candidates[1], candidates[2]),
                               (candidates[3], candidates[4])):
        print(f"   {optimized.label}: "
              f"{optimized.energy - initial.energy:+.8f} hartree "
              "from initial parameters; "
              f"{optimized.energy - candidates[0].energy:+.8f} hartree "
              "relative to HF.")
    print("   These are finite-budget results, not a guarantee of convergence.")
    print("3. No: energy weights every eigenstate by its energy, whereas "
          "ground-state fidelity counts only ground-state weight.")
    counterexample = next(
        ((lower, higher) for lower in candidates for higher in candidates
         if lower.energy < higher.energy - 1.0e-9
         and lower.fidelity < higher.fidelity - 1.0e-9), None)
    if counterexample is not None:
        lower, higher = counterexample
        print(f"   In this run, {lower.label} has lower energy but lower "
              f"fidelity than {higher.label} "
              f"({lower.fidelity:.6f} vs {higher.fidelity:.6f}).")
    else:
        print("   No counterexample appears among these candidates; "
              "that does not establish a general rule.")


def main():
    target = configure_target()
    hamiltonian, fci_energy, exact_state = water_active_space()
    hf_parameters = np.array([])
    uccsd_pool = stateprep.make_uccsd_operator_pool(NUM_QUBITS, NUM_ELECTRONS)
    upccgsd_pool = stateprep.make_upccgsd_operator_pool(NUM_QUBITS)
    # CUDA-Q Algorithms translates each fermionic excitation into a group
    # of Pauli rotations. The circuit takes one angle per excitation group.
    uccsd_words, uccsd_coefficients = (
        stateprep.get_fixed_parameter_ucc_pauli_lists(uccsd_pool, NUM_QUBITS))
    upccgsd_words, upccgsd_coefficients = (
        stateprep.get_fixed_parameter_ucc_pauli_lists(upccgsd_pool, NUM_QUBITS))
    uccsd_initial = RNG.uniform(-0.20, 0.20, len(uccsd_pool))
    upccgsd_initial = RNG.uniform(-0.20, 0.20, len(upccgsd_pool))

    print("Stretched H₂O / STO-3G, frozen-core CAS(2e,3o)")
    print(f"CUDA-Q target: {target}")
    print(f"Exact active-space FCI energy: {fci_energy:.8f} hartree")
    print(f"UCCSD parameters: {len(uccsd_pool)}; UpCCGSD parameters: {len(upccgsd_pool)}")
    print("\nRunning CUDA-Q VQE optimizations from initial parameters "
          f"(COBYLA, up to {MAX_EVALUATIONS} evaluations)...")
    uccsd_optimal, uccsd_evaluations = optimize(
        uccsd_initial, uccsd_words, uccsd_coefficients, hamiltonian)
    upccgsd_optimal, upccgsd_evaluations = optimize(
        upccgsd_initial, upccgsd_words, upccgsd_coefficients, hamiltonian)
    print(f"  UCCSD objective evaluations: {uccsd_evaluations}")
    print(f"  UpCCGSD objective evaluations: {upccgsd_evaluations}")

    candidates = [
        candidate("HF", hf_parameters, [], [], hamiltonian, exact_state),
        candidate("UCCSD initial parameters", uccsd_initial, uccsd_words,
                  uccsd_coefficients, hamiltonian, exact_state),
        candidate("UCCSD VQE", uccsd_optimal, uccsd_words, uccsd_coefficients,
                  hamiltonian, exact_state),
        candidate("UpCCGSD initial parameters", upccgsd_initial, upccgsd_words,
                  upccgsd_coefficients, hamiltonian, exact_state),
        candidate("UpCCGSD VQE", upccgsd_optimal, upccgsd_words,
                  upccgsd_coefficients, hamiltonian, exact_state),
    ]
    print_summary(candidates, fci_energy)
    print_coefficients(candidates, exact_state)
    print("\nCUDA-Q prepares each trial circuit and evaluates its energy with "
          "cudaq.observe. PySCF and dense diagonalization supply the small-model "
          "FCI reference needed for fidelity and CI-coefficient diagnostics; on "
          "hardware, each objective evaluation would require measurements.")
    print_answers(candidates)


if __name__ == "__main__":
    main()
