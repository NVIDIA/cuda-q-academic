# Implementation details — Exercise 4

The three effective gate Hamiltonians are visible in `scripts/exercise_4a.py`.
Time is measured in microseconds; Hamiltonians are in radians per microsecond
with hbar=1. H and X last 0.04 us. CX lasts 0.2/c us. The unwanted splitting
is zeta=0.25*c MHz. Drive detuning is zero. T1 is adjustable; pure-dephasing
lifetime Tphi stays at 30 us. The linear coupling rules are teaching assumptions.

CUDA-Q Dynamics evolves the normalized Choi state: a maximally entangled
system/reference state, with the gate Hamiltonian and collapse operators
acting only on the system. L1=|0><1|/sqrt(T1); Lphi=Z/sqrt(2*Tphi).
The reference is noiseless. One degree of freedom with dimension 4 (H/X) or
16 (CX) stores this composite density matrix, preserving system-first order.
This is a matrix representation, not a physical multilevel device.

The full channel E contains the intended U and the error. To attach error
AFTER the gate, N=E composed with U^-1. On the normalized Choi state,
J_N=(I tensor U*) J_E (I tensor U^T). Bell-basis diagonal entries give the
Pauli-twirled channel probabilities. H/X have four I/X/Y/Z outcomes; CX has
16 outcomes, labeled control then target. The identity entry is retained in
the saved model. Average gate fidelity is (d*p_identity+1)/(d+1).
The runtime adapts CUDA-Q 0.16 NVIDIA's reversed two-qubit tensor ordering;
saved labels remain control-first. Fidelity alone does not determine these
probabilities. The full error Choi matrix is also saved for verification.

The reduction preserves Pauli bias and within-CX correlations but discards
coherent channel terms and relaxation's nonunital shift. Independent local
gate channels omit cross-gate correlations, leakage, explicit spectator
evolution, idle errors and hardware fitting. For H/X, a neighbor is replaced
by a fixed-sign effective Z shift; for CX, the ZZ interaction is explicit.
Initialization and measurement are ideal. Other exercises' physical or logical
noise models are not part of this activity.

Gate simulations use adaptive ScipyZvodeIntegrator with atol=1e-13 and
rtol=1e-12. Schedules with 16 and 32 intervals are compared; this is a
schedule-refinement check, not a fixed-step integrator error estimate.
Channel trace preservation, positivity and normalized Pauli probabilities
are validated before exporting. Sampling uses one million shots, seed 42,
and Wilson 95% intervals. Intervals describe sampling only, not model error.

References: CUDA-Q 0.16 Dynamics and noise APIs:
https://nvidia.github.io/cuda-quantum/0.16.0/using/dynamics.html
https://nvidia.github.io/cuda-quantum/0.16.0/api/languages/python_api.html
