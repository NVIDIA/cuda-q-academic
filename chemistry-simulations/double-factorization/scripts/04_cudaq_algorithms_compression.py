#!/usr/bin/env python3
"""Exercise 4 — approximate an H4 Hamiltonian with X-DF and C-DF.

This exercise uses the CUDA-Q Algorithms explicit and compressed
double-factorization APIs. It builds a linear H4/STO-3G model, then runs two
complementary X-DF approximation sweeps and one X-DF/C-DF comparison:

1. increase ``threshold`` to stop the rank-revealing first factorization
   earlier;
2. keep ``threshold=0`` and impose a hard ``max_num_leaves`` budget; and
3. compare X-DF and compressed DF (C-DF) at the same leaf budget, with full
   X-DF as the exact reference.

Each approximation is reconstructed to chemist-notation ERIs, mapped to a
Jordan--Wigner Hamiltonian, and compared with the exact finite-basis model.

PySCF supplies the RHF integrals and a small-model FCI diagnostic. Every
factorization, reconstruction, and qubit-Hamiltonian operation is a
CUDA-Q Algorithms API call.

The small C-DF optimization is sensitive to threaded linear-algebra roundoff.
This standalone teaching script fixes its classical numerical libraries to one
thread before importing them so its displayed comparison is reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass
import os

# Set these before importing NumPy, SciPy, PySCF, or CUDA-Q Algorithms. The
# H4 example is small, so reproducible learner-visible diagnostics matter more
# here than threaded classical throughput.
for _thread_variable in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_thread_variable] = "1"

import numpy as np
import pyscf
from pyscf import fci, gto, scf

from cudaq_algorithms import chemistry
from cudaq_algorithms import double_factorization as df


BASIS = "sto-3g"
# The public CUDA-Q Algorithms helper detects both CuPy and a visible GPU.
# Use CuPy when possible; a CPU-only installation transparently uses NumPy.
BACKEND = "cupy" if df.cupy_gpu_available() else "numpy"

# Larger thresholds stop the first, rank-revealing X-DF factorization earlier.
THRESHOLDS = (0.0, 1.0e-5, 3.0e-2, 1.0e-1)
# With threshold fixed at zero, these are hard leaf budgets.
LEAF_BUDGETS = (1, 2, 4, 6)
CDF_LEAF_BUDGET = 4
CDF_MAX_ITERATIONS = 100
# Reconstructed C-DF tensors contain numerically tiny coefficients. Prune them
# consistently before counting flat Pauli words, rather than treating
# round-off-scale terms as learner-visible resources.
PAULI_COEFFICIENT_TOLERANCE = 1.0e-8


@dataclass(frozen=True)
class H4Model:
    """Spatial-orbital quantities used by the factorization APIs."""

    one_body: np.ndarray
    eri: np.ndarray
    nuclear_repulsion: float
    num_electrons: int


def build_h4() -> H4Model:
    """Run restricted Hartree--Fock for a reproducible linear H4 model."""

    molecule = gto.M(
        atom="H 0 0 0; H 0 0 1.2; H 0 0 2.4; H 0 0 3.6",
        unit="Angstrom",
        basis=BASIS,
        symmetry=False,
        verbose=0,
    )
    mean_field = scf.RHF(molecule).run(verbose=0)

    # CUDA-Q Algorithms chemistry bridge: spatial h_pq, chemist (pq|rs) ERIs,
    # and the classical nuclear-repulsion offset.
    one_body, eri, nuclear_repulsion = chemistry.from_pyscf(mean_field)
    return H4Model(
        one_body=np.asarray(one_body, dtype=float),
        eri=np.asarray(eri, dtype=float),
        nuclear_repulsion=float(nuclear_repulsion),
        num_electrons=int(molecule.nelectron),
    )


def fci_total_energy(model: H4Model, eri: np.ndarray) -> float:
    """Return a small-model PySCF FCI energy diagnostic in Hartree."""

    electronic_energy, _ = fci.direct_spin1.kernel(
        model.one_body,
        np.asarray(eri, dtype=float),
        model.one_body.shape[0],
        model.num_electrons,
    )
    return float(electronic_energy + model.nuclear_repulsion)


def pauli_word_count(model: H4Model, eri: np.ndarray) -> int:
    """Count JW Pauli words after the declared coefficient pruning."""

    hamiltonian = chemistry.qubit_hamiltonian(
        model.one_body,
        np.asarray(eri, dtype=float),
        scalar_offset=model.nuclear_repulsion,
        tolerance=PAULI_COEFFICIENT_TOLERANCE,
    )
    return int(hamiltonian.term_count)


def factorized_row(request: str, threshold: str, leaf_setting: str,
                   model: H4Model, reference_energy: float,
                   factorization: df.DoubleFactorization) -> dict[str, str]:
    """Collect approximation and flat-baseline diagnostics for one DF run."""

    # Hold the geometry and one-electron terms fixed. Feed the same rebuilt
    # ERIs to the CUDA-Q Algorithms Pauli mapping and the PySCF energy solver.
    reconstructed_eri = df.reconstruct_eri(factorization)
    pauli_terms = pauli_word_count(model, reconstructed_eri)
    energy_shift = fci_total_energy(model, reconstructed_eri) - reference_energy
    return {
        "request": request,
        "threshold": threshold,
        "leaf setting": leaf_setting,
        "actual leaves": str(factorization.num_leaves),
        "ERI residual": f"{df.factorization_error(model.eri, factorization):.3e}",
        "FCI shift (Ha)": f"{energy_shift:+.3e}",
        "JW words (tol=1e-8)": str(pauli_terms),
    }


def print_table(rows: list[dict[str, str]]) -> None:
    """Print a dependency-free table without hiding significant columns."""

    columns = list(rows[0])
    widths = {
        column: max(len(column), *(len(row[column]) for row in rows))
        for column in columns
    }
    print("  ".join(column.ljust(widths[column]) for column in columns))
    print("  ".join("-" * widths[column] for column in columns))
    for row in rows:
        print("  ".join(row[column].ljust(widths[column]) for column in columns))


def threshold_sweep(model: H4Model,
                    reference_energy: float) -> list[dict[str, str]]:
    """Hold the leaf cap open and vary the X-DF residual threshold."""

    rows = []
    for threshold in THRESHOLDS:
        factorization = df.explicit_double_factorization(
            model.eri,
            threshold=threshold,
            backend=BACKEND,
        )
        request = "Full X-DF" if threshold == 0.0 else "Threshold-truncated X-DF"
        rows.append(factorized_row(
            request,
            f"{threshold:.0e}",
            "—",
            model,
            reference_energy,
            factorization,
        ))
    return rows


def leaf_budget_sweep(model: H4Model,
                      reference_energy: float) -> list[dict[str, str]]:
    """Hold threshold at zero and vary the hard X-DF leaf budget."""

    rows = []
    for max_num_leaves in LEAF_BUDGETS:
        factorization = df.explicit_double_factorization(
            model.eri,
            threshold=0.0,
            max_num_leaves=max_num_leaves,
            backend=BACKEND,
        )
        rows.append(factorized_row(
            "Leaf-budget-truncated X-DF",
            "0e+00",
            str(max_num_leaves),
            model,
            reference_energy,
            factorization,
        ))
    return rows


def cdf_comparison(model: H4Model,
                   reference_energy: float) -> list[dict[str, str]]:
    """Compare C-DF and X-DF at one leaf count against full X-DF."""

    full_xdf = df.explicit_double_factorization(
        model.eri,
        threshold=0.0,
        backend=BACKEND,
    )
    budget_xdf = df.explicit_double_factorization(
        model.eri,
        threshold=0.0,
        max_num_leaves=CDF_LEAF_BUDGET,
        backend=BACKEND,
    )
    # C-DF fixes the number of orbital frames and optimizes their rotations
    # and general symmetric cores rather than merely dropping X-DF leaves.
    budget_cdf = df.compressed_double_factorization(
        model.eri,
        num_leaves=CDF_LEAF_BUDGET,
        max_iterations=CDF_MAX_ITERATIONS,
        backend=BACKEND,
    )
    return [
        factorized_row(
            "Full X-DF (exact reference)",
            "0e+00",
            "—",
            model,
            reference_energy,
            full_xdf,
        ),
        factorized_row(
            f"{CDF_LEAF_BUDGET}-leaf X-DF",
            "0e+00",
            str(CDF_LEAF_BUDGET),
            model,
            reference_energy,
            budget_xdf,
        ),
        factorized_row(
            f"{CDF_LEAF_BUDGET}-leaf C-DF",
            "—",
            f"{CDF_LEAF_BUDGET} (fixed)",
            model,
            reference_energy,
            budget_cdf,
        ),
    ]


def main() -> None:
    model = build_h4()
    # These baselines use the original integrals before any factorization.
    reference_energy = fci_total_energy(model, model.eri)
    baseline_terms = pauli_word_count(model, model.eri)

    print("H4/STO-3G X-DF/C-DF comparison through CUDA-Q Algorithms")
    print(f"Electrons: {model.num_electrons}; spatial orbitals: "
          f"{model.one_body.shape[0]}; JW qubits: {2 * model.one_body.shape[0]}")
    print(f"Factorization backend: {BACKEND}")
    print("Versions:", {
        "pyscf": pyscf.__version__,
        "numpy": np.__version__,
    })
    print(f"Unfactored JW baseline: {baseline_terms} Pauli words")
    print(f"Reference FCI total energy: {reference_energy:.12f} Ha")

    print("\n1. Threshold truncation: no hard leaf budget")
    threshold_rows = threshold_sweep(model, reference_energy)
    print_table(threshold_rows)

    print("\n2. Leaf-budget truncation: threshold fixed at zero")
    leaf_rows = leaf_budget_sweep(model, reference_energy)
    print_table(leaf_rows)

    print("\n3. Same four-leaf budget: X-DF vs C-DF")
    comparison_rows = cdf_comparison(model, reference_energy)
    print_table(comparison_rows)

    print("\nAnswers")
    first, last = threshold_rows[0], threshold_rows[-1]
    print(f"1. Threshold {first['threshold']} -> {last['threshold']}: leaves "
          f"{first['actual leaves']} -> {last['actual leaves']}; ERI residual "
          f"{first['ERI residual']} -> {last['ERI residual']}; JW words "
          f"{first['JW words (tol=1e-8)']} -> {last['JW words (tol=1e-8)']} "
          "at cutoff 1e-8. Fewer leaves need not mean fewer expanded Pauli words.")
    first, last = leaf_rows[0], leaf_rows[-1]
    print(f"2. Leaf cap {first['leaf setting']} -> {last['leaf setting']}: actual leaves "
          f"{first['actual leaves']} -> {last['actual leaves']}; ERI residual "
          f"{first['ERI residual']} -> {last['ERI residual']}; JW words "
          f"{first['JW words (tol=1e-8)']} -> {last['JW words (tol=1e-8)']}.")
    threshold_four = [row for row in threshold_rows if row['actual leaves'] == '4']
    capped_four = [row for row in leaf_rows if row['leaf setting'] == '4']
    if threshold_four and capped_four:
        metrics = ('actual leaves', 'ERI residual', 'FCI shift (Ha)',
                   'JW words (tol=1e-8)')
        for row in threshold_four:
            same = all(row[key] == capped_four[0][key] for key in metrics)
            print(f"   Threshold {row['threshold']} vs cap 4: "
                  f"{'same' if same else 'different'} displayed diagnostics. "
                  "The stopping controls differ; here both retain four X-DF leaves.")
    else:
        print("   These settings do not supply both four-leaf rows for comparison.")
    _, xdf, cdf = comparison_rows
    print(f"3. At budget {CDF_LEAF_BUDGET}, X-DF -> C-DF: ERI residual "
          f"{xdf['ERI residual']} -> {cdf['ERI residual']}; FCI shift "
          f"{xdf['FCI shift (Ha)']} -> {cdf['FCI shift (Ha)']} Ha; "
          f"JW words {xdf['JW words (tol=1e-8)']} -> {cdf['JW words (tol=1e-8)']}. "
          "C-DF adds nonlinear fitting; a better ERI fit does not guarantee "
          "a smaller energy error or fewer Pauli words.")


if __name__ == "__main__":
    main()
