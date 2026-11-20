#!/usr/bin/env python3
"""Exercise 1 — count fermionic terms, then print the default JW Hamiltonian.

Double factorization is not the default route from molecular integrals to a
qubit operator. The usual CUDA-Q Algorithms path is:

    spatial h_pq and ERIs (pq|rs)
      -> chemistry.spin_orbital_tensors
      -> fermion.jordan_wigner
      -> cudaq.SpinOperator

For convenience, chemistry.qubit_hamiltonian performs that entire path in one
call. This script uses both forms and verifies that they produce the same
Jordan–Wigner Pauli Hamiltonian.

It compares H2, a linear H4 chain, and H2O in STO-3G. It prints every
nonzero H2 coefficient and every H2 Jordan–Wigner Pauli word. A compact table
then compares the term counts and register sizes of all three molecules.

The pre-JW counts are tensor-coefficient entries, not unique physical
interactions. ERI symmetries repeat values, and Jordan–Wigner combines equal
Pauli words. Their purpose is to make the growth from a two-index matrix to a
four-index tensor visible before factorization.
"""

from __future__ import annotations

from dataclasses import dataclass

import cudaq
import cudaq_algorithms
import numpy as np
import pyscf
from pyscf import gto, scf

from cudaq_algorithms import chemistry, fermion


BASIS = "sto-3g"
COEFFICIENT_TOLERANCE = 1.0e-10
DISTINCT_VALUE_DECIMALS = 10
PRINT_PRECISION = 8


@dataclass(frozen=True)
class MoleculeSpec:
    """A fixed small molecular model for the size comparison."""

    label: str
    atom: str
    unit: str


@dataclass(frozen=True)
class ModelResult:
    """Counts and H2-only printing data produced by one molecular model."""

    spec: MoleculeSpec
    num_electrons: int
    num_spatial_orbitals: int
    num_qubits: int
    spatial_one_terms: int
    spatial_two_terms: int
    distinct_spatial_eri_values: int
    jw_pauli_terms: int
    api_difference: float
    one_body: np.ndarray
    eri: np.ndarray
    jw_hamiltonian: cudaq.SpinOperator


MOLECULES = (
    MoleculeSpec(
        label="H2/STO-3G",
        atom="H 0 0 0; H 0 0 1.4",
        unit="Bohr",
    ),
    MoleculeSpec(
        label="linear H4/STO-3G",
        atom="H 0 0 0; H 0 0 1.2; H 0 0 2.4; H 0 0 3.6",
        unit="Angstrom",
    ),
    MoleculeSpec(
        label="H2O/STO-3G",
        atom="O 0 0 0; H 0 -0.757 0.587; H 0 0.757 0.587",
        unit="Angstrom",
    ),
)


def nonzero_entries(array: np.ndarray) -> int:
    """Count coefficients that survive the declared numerical threshold."""

    return int(np.count_nonzero(np.abs(array) > COEFFICIENT_TOLERANCE))


def distinct_nonzero_values(array: np.ndarray) -> int:
    """Count distinct real coefficients after documented display rounding."""

    values = np.asarray(array)[np.abs(array) > COEFFICIENT_TOLERANCE]
    return int(np.unique(np.round(values, DISTINCT_VALUE_DECIMALS)).size)


def print_spatial_coefficients(one_body: np.ndarray, eri: np.ndarray) -> None:
    """Print every nonzero spatial one- and two-electron coefficient.

    These are the compact, spatial-orbital inputs returned by
    chemistry.from_pyscf. They are not yet spin-orbital fermion operators:
    spin expansion happens in chemistry.spin_orbital_tensors below.
    """

    print("\nSpatial one-electron coefficients h_pq "
          f"({nonzero_entries(one_body)} nonzero):")
    print("coefficient        coefficient label")
    for p, q in np.argwhere(np.abs(one_body) > COEFFICIENT_TOLERANCE):
        print(f"{one_body[p, q]:+.{PRINT_PRECISION}f}    h[{p},{q}]")

    print("\nSpatial two-electron ERI coefficients "
          f"({nonzero_entries(eri)} nonzero):")
    print("coefficient        ERI label")
    for p, q, r, s in np.argwhere(np.abs(eri) > COEFFICIENT_TOLERANCE):
        print(f"{eri[p, q, r, s]:+.{PRINT_PRECISION}f}    "
              f"({p}{q}|{r}{s})")


def sorted_pauli_terms(operator: cudaq.SpinOperator,
                       num_qubits: int) -> list[tuple[float, str]]:
    """Return all combined Pauli terms, ordered by weight then word.

    get_pauli_word(num_qubits) pads identities, making the register width
    visible. CUDA-Q displays the word from q0 at the left to the highest qubit
    at the right: for four qubits, ZIII means Z on q0.
    """

    terms = []
    for term in operator:
        coefficient = complex(term.evaluate_coefficient())
        if abs(coefficient.imag) > COEFFICIENT_TOLERANCE:
            raise ValueError(f"Expected a real Hamiltonian coefficient, got {coefficient}.")
        word = str(term.get_pauli_word(num_qubits))
        terms.append((float(coefficient.real), word))
    return sorted(
        terms,
        key=lambda row: (sum(letter != "I" for letter in row[1]), row[1]),
    )


def pauli_term_map(operator: cudaq.SpinOperator,
                   num_qubits: int) -> dict[str, float]:
    """Canonicalize an operator into a padded word-to-coefficient mapping."""

    return {word: coefficient
            for coefficient, word in sorted_pauli_terms(operator, num_qubits)}


def build_model(spec: MoleculeSpec):
    """Run RHF and return spatial integrals, spin-orbital tensors, and JW H."""

    molecule = gto.M(
        atom=spec.atom,
        unit=spec.unit,
        basis=BASIS,
        symmetry=False,
        verbose=0,
    )
    mean_field = scf.RHF(molecule).run(verbose=0)

    # Public API 1: obtain h_pq, chemist-notation ERIs, and nuclear repulsion
    # from the converged PySCF mean field.
    one_body, eri, nuclear_repulsion = chemistry.from_pyscf(mean_field)
    one_body = np.asarray(one_body, dtype=float)
    eri = np.asarray(eri, dtype=float)

    # Public API 2: make the interleaved-spin tensors consumed by the fermion
    # transform. They contain coefficients of a†_i a_j and
    # a†_i a†_j a_k a_l, respectively.
    one_body_so, two_body_so = chemistry.spin_orbital_tensors(one_body, eri)

    # Public API 3: explicitly perform the Jordan–Wigner transform.
    direct_jw = fermion.jordan_wigner(
        one_body_so, two_body_so, scalar_offset=nuclear_repulsion)

    # Convenience API: this starts from spatial integrals and performs the
    # spin expansion plus the same Jordan–Wigner transform.
    bridge_jw = chemistry.qubit_hamiltonian(
        one_body, eri, scalar_offset=nuclear_repulsion)

    return (molecule, one_body, eri, one_body_so, two_body_so, direct_jw,
            bridge_jw)


def analyze_model(spec: MoleculeSpec) -> ModelResult:
    """Build one molecular model and return its term counts."""

    (molecule, one_body, eri, one_body_so, two_body_so, direct_jw,
     bridge_jw) = build_model(spec)
    num_spatial_orbitals = one_body.shape[0]
    num_qubits = one_body_so.shape[0]

    # Verify the explicit and convenience API paths coefficient by coefficient.
    direct_terms = pauli_term_map(direct_jw, num_qubits)
    bridge_terms = pauli_term_map(bridge_jw, num_qubits)
    all_words = set(direct_terms) | set(bridge_terms)
    largest_difference = max(
        (abs(direct_terms.get(word, 0.0) - bridge_terms.get(word, 0.0))
         for word in all_words),
        default=0.0,
    )
    if largest_difference > COEFFICIENT_TOLERANCE:
        raise RuntimeError(
            f"JW API paths disagree by {largest_difference:.3e} for {spec.label}.")

    return ModelResult(
        spec=spec,
        num_electrons=int(molecule.nelectron),
        num_spatial_orbitals=num_spatial_orbitals,
        num_qubits=num_qubits,
        spatial_one_terms=nonzero_entries(one_body),
        spatial_two_terms=nonzero_entries(eri),
        distinct_spatial_eri_values=distinct_nonzero_values(eri),
        jw_pauli_terms=int(bridge_jw.term_count),
        api_difference=largest_difference,
        one_body=one_body,
        eri=eri,
        jw_hamiltonian=bridge_jw,
    )


def print_full_h2(result: ModelResult) -> None:
    """Print the full pre- and post-JW list for the first, smallest model."""

    print(f"\n{'=' * 78}\nFull default representation: {result.spec.label}")
    print(f"{'=' * 78}")
    print(f"Electrons:                         {result.num_electrons}")
    print(f"Spatial orbitals:                  {result.num_spatial_orbitals}")
    print(f"Spin orbitals / JW qubits:         {result.num_qubits}")
    print("\nNonzero coefficient entries above "
          f"{COEFFICIENT_TOLERANCE:.0e}:")
    print(f"  spatial one-electron h_pq:       {result.spatial_one_terms:4d}"
          f" / {result.one_body.size}")
    print(f"  spatial two-electron ERIs:       {result.spatial_two_terms:4d}"
          f" / {result.eri.size}")
    print(f"  distinct nonzero ERI values:     "
          f"{result.distinct_spatial_eri_values:4d}"
          f" (rounded to {DISTINCT_VALUE_DECIMALS} decimals)")
    print_spatial_coefficients(result.one_body, result.eri)
    print(f"\nCombined JW Pauli words:           {result.jw_pauli_terms}")
    print("API check: fermion.jordan_wigner and "
          f"chemistry.qubit_hamiltonian differ by {result.api_difference:.3e}")
    print("\ncoefficient        Jordan–Wigner Pauli word")
    for coefficient, word in sorted_pauli_terms(
            result.jw_hamiltonian, result.num_qubits):
        print(f"{coefficient:+.{PRINT_PRECISION}f}    {word}")


def print_comparison_table(results: list[ModelResult]) -> None:
    """Print term and register counts for H2, H4, and H2O."""

    rows = [{
        "molecule": result.spec.label,
        "electrons": str(result.num_electrons),
        "spatial orbitals": str(result.num_spatial_orbitals),
        "JW qubits": str(result.num_qubits),
        "h_pq terms": str(result.spatial_one_terms),
        "(pq|rs) ERI terms": str(result.spatial_two_terms),
        "distinct ERI values": str(result.distinct_spatial_eri_values),
        "JW Pauli words": str(result.jw_pauli_terms),
    } for result in results]
    columns = list(rows[0])
    widths = {
        column: max(len(column), *(len(row[column]) for row in rows))
        for column in columns
    }
    print("\nTerm-count comparison: default, unfactored representation")
    print("  ".join(column.ljust(widths[column]) for column in columns))
    print("  ".join("-" * widths[column] for column in columns))
    for row in rows:
        print("  ".join(row[column].ljust(widths[column]) for column in columns))


def main() -> None:
    print("Default molecular-integral to Jordan–Wigner comparison")
    print("Pauli words are sorted by non-identity weight, then alphabetically.")
    print("Versions:", {
        "cudaq": cudaq.__version__,
        "cudaq_algorithms": cudaq_algorithms.__version__,
        "pyscf": pyscf.__version__,
        "numpy": np.__version__,
    })
    results = [analyze_model(spec) for spec in MOLECULES]
    print_full_h2(results[0])
    print_comparison_table(results)

    h2 = results[0]
    displayed_values, counts = np.unique(
        np.round(h2.eri[np.abs(h2.eri) > COEFFICIENT_TOLERANCE], PRINT_PRECISION),
        return_counts=True)
    repeat_index = int(np.argmax(counts))
    print("\nAnswers")
    print(f"1. {len(displayed_values)} distinct displayed nonzero ERI values; "
          f"{displayed_values[repeat_index]:.{PRINT_PRECISION}f} occurs "
          f"{counts[repeat_index]} times.")
    print("2. " + "; ".join(
        f"{result.spec.label}: {result.spatial_two_terms} nonzero ERI entries, "
        f"{result.jw_pauli_terms} JW Pauli words"
        for result in (results[0], results[2])) + ".")
    print("3. Symmetry-related duplicates can share storage, but symmetry only "
          "reduces a constant factor in the general N^4 ERI growth. "
          "DF also exploits relationships among different values.")


if __name__ == "__main__":
    main()
