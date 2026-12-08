#!/usr/bin/env python3
"""Exercise 5 — encode one C-DF Hamiltonian in two ways.

Exercise 4 studies factorization accuracy. Here one four-leaf C-DF Hamiltonian
is encoded directly from its frames and as a flat list of Pauli words.
The default run reports construction metrics. Add --validate to execute both
CUDA-Q circuits on a Hartree-Fock input and check their recovered H|HF> action.

``DoubleFactorizedEncoding`` is NVIDIA's user-written worked example of the
public ``BlockEncoding`` protocol; it is vendored in ``scripts/support`` and
is not an import from the installed ``cudaq_algorithms`` package.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os

# Stabilize the small learner-visible nonconvex C-DF comparison before NumPy,
# SciPy, PySCF, or CUDA-Q Algorithms loads a threaded BLAS runtime.
for _thread_variable in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_thread_variable] = "1"

import cudaq
import numpy as np
from pyscf import gto, scf

from cudaq_algorithms import BlockEncoding, PauliLCU, chemistry, state_from
from cudaq_algorithms import double_factorization as df
from cudaq_algorithms import sim_utils


from support.df_encoding import DoubleFactorizedEncoding


BASIS = "sto-3g"
LEAF_BUDGET = 4
CDF_MAX_ITERATIONS = 100
COEFFICIENT_TOLERANCE = 1.0e-8


@dataclass(frozen=True)
class H4Model:
    one_body: np.ndarray
    eri: np.ndarray
    nuclear_repulsion: float
    num_electrons: int


def configure_target() -> str:
    """Use NVIDIA FP64 by default; permit an explicit simulator override."""

    target = os.environ.get("CUDAQ_DEFAULT_SIMULATOR", "nvidia")
    if target == "nvidia":
        cudaq.set_target(
            "nvidia", option=os.environ.get("CUDAQ_TARGET_OPTION", "fp64"))
    else:
        cudaq.set_target(target)
    return cudaq.get_target().name


def build_h4() -> H4Model:
    molecule = gto.M(
        atom="H 0 0 0; H 0 0 1.2; H 0 0 2.4; H 0 0 3.6",
        unit="Angstrom",
        basis=BASIS,
        symmetry=False,
        verbose=0,
    )
    mean_field = scf.RHF(molecule).run(verbose=0)
    one_body, eri, nuclear_repulsion = chemistry.from_pyscf(mean_field)
    return H4Model(
        one_body=np.asarray(one_body, dtype=float),
        eri=np.asarray(eri, dtype=float),
        nuclear_repulsion=float(nuclear_repulsion),
        num_electrons=int(molecule.nelectron),
    )


def hartree_fock_ket(num_qubits: int, num_electrons: int) -> np.ndarray:
    """Occupy the first spin orbitals: q0 is the least significant index bit."""
    ket = np.zeros(1 << num_qubits, dtype=np.complex128)
    ket[(1 << num_electrons) - 1] = 1.0
    return ket


def encoded_action(encoding: BlockEncoding, ket: np.ndarray) -> np.ndarray:
    """Run an encoding and return H|ket> from its all-zero-ancilla block."""

    state = cudaq.get_state(encoding.encode_kernel(), state_from(ket))
    # In the zero-ancilla sector the raw amplitudes are H|ket⟩ / alpha.
    # Restore the scale before comparing them with the dense matrix product.
    return encoding.alpha * sim_utils.good_subspace(encoding, state)


def build_encodings(model: H4Model, factorization: df.DoubleFactorization):
    """Construct both representations from the same factorized integrals."""
    # The flat path expands fitted ERIs into Pauli words. The structured
    # path below passes the same fit directly to the orbital-frame encoding.
    reconstructed_eri = df.reconstruct_eri(factorization)
    hamiltonian = chemistry.qubit_hamiltonian(
        model.one_body,
        reconstructed_eri,
        scalar_offset=model.nuclear_repulsion,
        tolerance=COEFFICIENT_TOLERANCE,
    )
    flat = PauliLCU(
        hamiltonian, coefficient_threshold=COEFFICIENT_TOLERANCE)
    structured = DoubleFactorizedEncoding(
        model.one_body,
        factorization,
        scalar_offset=model.nuclear_repulsion,
        coefficient_threshold=COEFFICIENT_TOLERANCE,
    )

    assert isinstance(structured, BlockEncoding)
    return hamiltonian, flat, structured


def validate_action(hamiltonian, flat: PauliLCU,
                    structured: DoubleFactorizedEncoding,
                    ket: np.ndarray) -> float:
    """Maximum amplitude discrepancy for this input, not an operator norm."""
    matrix = np.asarray(
        hamiltonian.to_matrix(
            {qubit: 2 for qubit in range(hamiltonian.qubit_count)}),
        dtype=np.complex128,
    )
    expected = matrix @ ket
    errors = [float(np.max(np.abs(encoded_action(encoding, ket) - expected)))
              for encoding in (flat, structured)]
    if max(errors) > 1.0e-8:
        raise RuntimeError(f"HF-action validation failed: {errors}")
    return max(errors)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate", action="store_true",
        help="also execute both encodings on HF (can be slow on CPU)")
    # In Jupyter, the kernel owns the command-line arguments.
    args = parser.parse_args(None if "__file__" in globals() else [])
    target = configure_target()
    model = build_h4()
    # NumPy computes the classical fit for this small H₄ example. The
    # CUDA-Q target selected above executes the optional circuit check.
    backend = "numpy"

    factorization = df.compressed_double_factorization(
        model.eri, num_leaves=LEAF_BUDGET,
        max_iterations=CDF_MAX_ITERATIONS, backend=backend)
    hamiltonian, flat, structured = build_encodings(model, factorization)

    print("H4/STO-3G: two encodings of the same four-leaf C-DF Hamiltonian")
    if target == "nvidia":
        print("CUDA-Q target: nvidia; option: "
              f"{os.environ.get('CUDAQ_TARGET_OPTION', 'fp64')}")
    else:
        print(f"CUDA-Q target: {target}")
    print(f"Classical factorization backend: {backend}")
    print(f"Coefficient cutoff: {COEFFICIENT_TOLERANCE:.0e} hartree")
    print("Shared ERI residual: "
          f"{df.factorization_error(model.eri, factorization):.2e} hartree")
    print(f"\n{'LCU representation':<35} {'Branches':>8}   alpha (hartree)")
    print(f"{'C-DF expanded into Pauli words':<35} {flat.num_terms:8d}   "
          f"{flat.alpha:.4f}")
    print(f"{'C-DF encoded directly':<35} {structured.num_terms:8d}   "
          f"{structured.alpha:.4f}")
    print(f"\nDirect DF frames: {structured.num_frames}")
    print(f"Spatial Givens rotations in SELECT: {structured.num_givens_rotations}")
    if args.validate:
        ket = hartree_fock_ket(2 * model.one_body.shape[0], model.num_electrons)
        error = validate_action(hamiltonian, flat, structured, ket)
        print(f"\nMax HF-action amplitude discrepancy: {error:.2e}")
    else:
        print("\nConstruction metrics only; circuit check: add --validate")

    print("\nAnswers")
    print("1. No: both use the same fitted ERIs, so the ERI residual is shared. "
          "Only the encoding changes; each representation also applies the "
          "stated coefficient pruning.")
    if np.isclose(flat.alpha, structured.alpha, rtol=1e-12, atol=0.0):
        comparison = "The alphas are equal to numerical precision."
    else:
        smaller = "direct" if structured.alpha < flat.alpha else "flat"
        comparison = f"The {smaller} encoding has the smaller alpha."
    print(f"2. Flat -> direct: {flat.num_terms} -> {structured.num_terms} branches; "
          f"alpha {flat.alpha:.4f} -> {structured.alpha:.4f}. {comparison} "
          "For the same H and input, P(zero label)=||H|psi>||^2/alpha^2; "
          "smaller alpha gives higher probability, not a different normalized state.")
    print(f"3. {factorization.num_leaves} leaf frames + one corrected one-electron "
          f"frame = {structured.num_frames} frames; "
          f"{structured.num_givens_rotations} spatial Givens rotations change "
          "frames inside SELECT. These are not native-gate counts. "
          "Compare full PREPARE/SELECT/UNPREPARE costs under the same "
          "compilation before declaring a cheaper circuit.")


if __name__ == "__main__":
    main()
