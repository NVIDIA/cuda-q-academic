"""Optional exercise — trade Hamiltonian accuracy for LCU SELECT cost.

The model is a four-site, inhomogeneous transverse-field Ising chain.  It has
weak terms that a coefficient threshold can remove.  This exercise reports:

* the retained Pauli terms, label-ancilla width, and LCU normalization;
* the error made by replacing the original Hamiltonian H with H_epsilon; and
* generic CUDA-Q gate counts for SELECT alone.

Run from exercise/:

    python 04_lcu_settings_lab.py

The resource counts are compiler-level counts of CUDA-Q's controlled-gate
representation, not a hardware-specific or fault-tolerant estimate.
"""

from __future__ import annotations

import cudaq
import numpy as np

from cudaq_algorithms import PauliLCU, sim_utils
from cudaq_algorithms.pauli_lcu import select

from lcu_model import (THRESHOLD_TFIM_TERMS, basis_state, configure_target,
                       dense_hamiltonian, numerical_tolerance)

# These thresholds retain all 7 terms, then 5 terms, then 3 terms. Change or
# extend this tuple and rerun to make your own accuracy-cost curve.
THRESHOLDS = (0.0, 0.10, 0.40)


def select_resource_summary(encoding: PauliLCU) -> tuple[int, int, int, int]:
    """Return generic CUDA-Q resource counts for SELECT, not full LCU.

    PauliLCU has no Trotter-style resource-summary method. CUDA-Q's generic
    estimator can count the compiled SELECT kernel directly. Keep all
    encoding data in host-side variables before defining the kernel: CUDA-Q
    kernels capture arrays and scalar register widths, not Python objects.
    """
    _, controls, operations, lengths, signs = encoding.kernel_args
    num_system = encoding.num_system
    num_ancilla = encoding.num_ancilla

    @cudaq.kernel
    def select_only():
        system = cudaq.qvector(num_system)
        ancilla = cudaq.qvector(num_ancilla)
        select(ancilla, system, controls, operations, lengths, signs)

    resources = cudaq.estimate_resources(select_only)
    return (resources.count(), resources.multi_qubit_gate_count,
            resources.depth, resources.num_qubits)


def hamiltonian_from_encoding(encoding: PauliLCU) -> np.ndarray:
    """Build H_epsilon independently from PauliLCU's retained term list."""
    return dense_hamiltonian(encoding.terms)


def removed_terms(encoding: PauliLCU) -> str:
    """Return original terms discarded by this encoding's threshold."""
    retained_words = {word for _, word in encoding.terms}
    removed = [(coefficient, word)
               for coefficient, word in THRESHOLD_TFIM_TERMS
               if word not in retained_words]
    if not removed:
        return "none"
    return ", ".join(f"{coefficient:+.2f} {word}" for coefficient, word in removed)


def main() -> None:
    print(f"CUDA-Q target: {configure_target()}")
    tolerance = numerical_tolerance()
    original_hamiltonian = dense_hamiltonian(THRESHOLD_TFIM_TERMS)
    psi = basis_state(0, num_qubits=4)

    print("\nFour-site inhomogeneous transverse-field Ising Hamiltonian")
    print(" H = 1.00 X0 + 0.80 X1 + 0.25 X2 + 0.08 X3")
    print("     - 0.90 Z0Z1 - 0.30 Z1Z2 - 0.06 Z2Z3")
    print("\n threshold  terms  ancillas  alpha  ||H-H_eps||_F  "
          "SELECT gates  saved  multi-Q  saved  depth")
    baseline = PauliLCU(THRESHOLD_TFIM_TERMS, coefficient_threshold=0.0)
    baseline_select_gates, baseline_multi_qubit_gates, _, _ = (
        select_resource_summary(baseline))
    results = []

    for threshold in THRESHOLDS:
        encoding = PauliLCU(THRESHOLD_TFIM_TERMS,
                            coefficient_threshold=threshold)
        truncated_hamiltonian = hamiltonian_from_encoding(encoding)

        # Validate the *new* block encoding, then measure how much that new
        # operator differs from the original physical Hamiltonian.
        flagged = np.asarray(sim_utils.action(encoding, psi),
                             dtype=np.complex128)
        expected = truncated_hamiltonian @ psi / encoding.alpha
        block_residual = np.linalg.norm(flagged - expected)
        model_error = np.linalg.norm(original_hamiltonian - truncated_hamiltonian)
        select_gates, multi_qubit_gates, depth, _ = (
            select_resource_summary(encoding))
        saved_select_gates = baseline_select_gates - select_gates
        saved_multi_qubit_gates = baseline_multi_qubit_gates - multi_qubit_gates

        print(f" {threshold:8.2f}  {encoding.num_terms:5d}  "
              f"{encoding.num_ancilla:8d}  {encoding.alpha:5.2f}  "
              f"{model_error:13.6f}  "
              f"{select_gates:12d}  {saved_select_gates:5d}  "
              f"{multi_qubit_gates:7d}  {saved_multi_qubit_gates:5d}  "
              f"{depth:5d}")
        print(f"             removed: {removed_terms(encoding)}")
        print()

        assert block_residual < tolerance
        results.append((threshold, encoding.num_ancilla, removed_terms(encoding),
                        saved_select_gates, saved_multi_qubit_gates,
                        float(model_error), select_gates))

    print("\nAnswers")
    print("1. Removed terms and label width (compared with epsilon=0):")
    for threshold, ancillas, removed, *_ in results:
        change = "shrinks" if ancillas < baseline.num_ancilla else "unchanged"
        print(f"   epsilon={threshold:.2f}: {removed}; "
              f"{ancillas} label ancillas ({change}).")
    print("2. Gate savings relative to epsilon=0 (SELECT only):")
    for threshold, _, _, saved_select, saved_multi, *_ in results:
        print(f"   epsilon={threshold:.2f}: {saved_select} SELECT gates, "
              f"{saved_multi} multi-qubit gates saved.")
    feasible = [row for row in results if row[5] <= 0.5]
    if feasible:
        chosen = min(feasible, key=lambda row: (row[6], row[5]))
        print(f"3. Choose epsilon={chosen[0]:.2f}: error={chosen[5]:.6f} <= 0.5, "
              f"saving {chosen[3]} SELECT gates. This has the fewest SELECT gates "
              "among the supplied thresholds within budget (ties favor lower error). "
              "Savings come from changing H, not from an exact rewrite.")
    else:
        print("3. None of the supplied thresholds meets the 0.5 error budget.")


if __name__ == "__main__":
    main()
