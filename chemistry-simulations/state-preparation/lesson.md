# Lesson 1 — State Preparation

A quantum algorithm starts with a prepared state. This lesson uses molecular
examples to compare simple reference states with circuits that capture more
electron correlation, and to judge their usefulness with CUDA-Q.

**Prerequisites:** Be comfortable with qubits, basic gates, measurement, and
state-vector notation. Basic Python is enough to run the provided scripts;
the chemistry concepts are introduced as needed.

**What You Will Do:** By the end, you should be able to:

- Explain why the input state affects an algorithm's usefulness.
- Compare simple and correlated molecular state preparations.
- Assess preparation quality alongside its computational cost.

**Key Terminology:** Hartree–Fock, UCCSD, VQE.

**CUDA-Q Syntax:** `stateprep.hartree_fock` · `cudaq.observe`.

**Solutions:** The [exercise scripts](exercise/) contain the worked examples.

Run the notebook from this lesson folder in a CUDA-Q 0.15 environment with CUDA-Q Algorithms 0.1.0 and PySCF.

## Motivation

Many quantum algorithms depend on preparing a useful input state efficiently. An
arbitrary $n$-qubit state generally requires exponentially many parameters,
so efficient preparation relies on physical or algorithmic structure. A
correlated molecular state, probability distribution, or encoded dataset may
require substantial circuit depth or classical preprocessing.

![Three example problems that need state prep: quantum phase estimation for molecular eigenenergies, Hamiltonian simulation for physical dynamics, and quantum amplitude estimation for financial expected values.](images/state-preparation-algorithms.png)

The above figure show three common examples that all assume a specific input state before the algorithm might promise any theoretical advantage.

## Assessing a prepared state

When a trusted target state $|\psi\rangle$ is available, **fidelity**

$$
F(|\phi\rangle,|\psi\rangle)
= |\langle\psi|\phi\rangle|^2
$$

measures how close a prepared pure state $|\phi\rangle$ is to it: $F=1$
means the states agree up to an unobservable global phase, and $F=0$ means
they are orthogonal. In the following examples, we explore small problems where
we can compute the target and prepared states and compare their fidelity. In a
realistic large problem, a known and easily prepared target is usually unavailable.

For [quantum phase estimation (QPE)](https://github.com/NVIDIA/cuda-q-academic/blob/main/chemistry-simulations/qpe.ipynb), the important quantity is the overlap
between the prepared input state and the ground state. If
$|\psi_0\rangle$ is the ground state with energy $E_0$, ideal QPE produces
that ground-state energy with probability

$$
P(\text{QPE returns }E_0)=|\langle\psi_0|\phi\rangle|^2=F_0.
$$

In other words, the ground-state fidelity of the input is the chance that QPE
returns the ground-state energy in an ideal run. QPE can refine the energy of
amplitude already present in the input, but it cannot create missing
ground-state amplitude.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 1 — match a one-qubit unitary</h3>

<p>Open CUDA-Q Academic's <a href="https://nvidia.github.io/cuda-q-academic/ai-for-quantum/widgets/unitary_widget.html">Quantum Unitary Matching widget</a>. Use the available gates to match a target single-qubit unitary, then compare your unitary on the computational, X-basis, and Y-basis inputs. A circuit that acts correctly on one input need not implement the intended operation on every state. Reflect on the contrast: this widget works in a tiny one-qubit space, while an unconstrained <em>n</em>-qubit state or unitary has exponentially many degrees of freedom. Efficient state preparation needs physical or algorithmic structure.</p>

</div>

## Preparing a simple molecular initial state: Hartree–Fock

For chemistry, our goal is to write a quantum circuit that prepares a state
close to the chosen molecular model's electronic ground-state wavefunction.

![Workflow from an H2 molecule through electronic integrals and a Jordan–Wigner qubit mapping to Hartree–Fock orbital occupations and an X-gate preparation circuit.](images/molecule-to-hf-circuit-v2.svg)


In the above figure, the first two cards are classical. From a geometry and orbital basis set, we
compute electronic integrals and solve the Hartree–Fock (HF) self-consistent
field equations. In practice, packages such as `PySCF` compute the
one- and two-electron integrals and solve these equations. HF selects the
lowest-energy **single Slater determinant**: an antisymmetrized occupation
pattern of molecular spin orbitals. This is a standard first step of classical electronic structure methods.

The middle card applies the Jordan–Wigner mapping: orbital occupations become
qubit occupations. Throughout these lessons, occupation kets run from the
highest-numbered qubit to $q_0$, matching the binary representation of CUDA-Q
statevector indices: $q_0$ contributes $2^0$. CUDA-Q sample bitstrings and
Pauli strings put $q_0$ first instead. Thus the HF ket below is displayed as
$|0011\rangle_{q_3q_2q_1q_0}$ here but would be reported as `"1100"` by
`cudaq.sample`. For minimal, closed-shell H₂,
the two spin orbitals associated with the bonding spatial orbital are occupied,
so

$$
|\Phi_{\mathrm{HF}}^{\mathrm{H}_2}\rangle
= |0011\rangle_{q_3q_2q_1q_0}.
$$

Thus $X$ gates on $q_0$ and $q_1$ prepare the HF state where electrons are in orbital 0 and orbital 1.

The [CUDA-Q Algorithms](https://nvidia.github.io/cudaq-algorithms/guide/state_prep.html) library implements the final circuit with
`stateprep.hartree_fock()`. It prepares the library's canonical closed-shell
occupation by flipping the first `num_electrons` qubits; it does not solve HF
or accept an arbitrary occupation pattern. For an explicit or open-shell occupation, use
`stateprep.hartree_fock_occupation()`. A different mapping needs its own
mapping-consistent preparation pattern.


To obtain the HF energy, prepare
$|\Phi_{\mathrm{HF}}\rangle$ and evaluate the expectation value of the
encoded qubit Hamiltonian:

$$
E_{\mathrm{HF}}
= \langle\Phi_{\mathrm{HF}}|H|\Phi_{\mathrm{HF}}\rangle.
$$

Here $H=\sum_j h_jP_j$ is written as Pauli strings $P_j$ determined from the Jordan-Wigner mapping performed earlier. In CUDA-Q,
[`cudaq.observe`](https://nvidia.github.io/cuda-quantum/latest/api/languages/python_api.html#cudaq.observe)`(Phi_hf, H).expectation()` performs that
expectation-value computation.






<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 2 — establish the Hartree–Fock baseline</h3>

<p>Answers to these questions are printed in the script’s output.</p>

<p>Run <code>python 02_hartree_fock_reference.py</code> from <code>exercise/</code>. It maps H₂/STO-3G integrals with CUDA-Q Algorithms' <code>chemistry.qubit_hamiltonian</code>. The HF reference is prepared with <code>stateprep.hartree_fock</code>, and CUDA-Q's <code>cudaq.observe</code> evaluates its energy. Compare the printed results for H₂ and stretched H₂O.</p>

<ol>
<li>How far above the ground-state reference energy is the HF energy for each molecule, in Hartrees?</li>
<li>Which molecule has the larger energy difference?</li>
<li>In each table's <code>weight</code> column, is the first entry close to 1, and do any other rows have nonzero entries?</li>
<li>For which molecule is the first entry in the <code>weight</code> column smaller?</li>
</ol>

<p>You do not need to interpret <code>CI coefficient</code> or <code>weight</code> yet—just note the numerical pattern. The next section explains what these columns mean and how they help us assess the HF state.</p>

</div>

[Run example](exercise/02_hartree_fock_reference.py)

## Building correlated states with quantum circuits

The goal is to prepare a circuit state close to the ground state, even though
the full $n$-qubit Hilbert space grows exponentially.

HF contains exactly one allowed Slater determinant; the
exact ground state is generally a linear combination of the allowed
Slater determinants.

$$
|\Psi_0\rangle = \sum_D c_D |D\rangle,
$$

where each $|D\rangle$ is a Slater determinant and $c_D$ is its
**configuration interaction (CI) coefficient**, the probability amplitude of
that determinant in the ground state. In this orthonormal determinant basis,
its **weight** is $|c_D|^2$, and the weights sum to one for a normalized state.
The coefficient carries sign or phase information; the weight describes how
much of the state lies in that determinant. The tables in Exercise 2 list
these coefficients and weights (only the leading contributions for H₂O).

The HF determinant's weight in the FCI ground state is
$|\langle\Phi_{\mathrm{HF}}|\Psi_0\rangle|^2$, the HF ground-state
fidelity printed by the script. A weight below one means that other
determinants contribute. The need for several nonnegligible coefficients is
**electron correlation**: the many-electron physics absent from the
single-Slater-determinant mean-field approximation.

HF can be a strong reference for a closed-shell molecule near equilibrium, but it often loses quality near bond dissociation, near-degenerate orbitals, open-shell states, or strongly correlated regimes.

Within a chosen orbital basis and active space, **full configuration
interaction** (FCI) diagonalizes the Hamiltonian in the complete Slater
determinant basis. Its lowest eigenvalue, $E_{\mathrm{FCI}}$, is therefore the exact
ground-state energy *for that finite model*. HF is restricted to one of those
Slater determinants, so its variational energy satisfies
$E_{\mathrm{HF}}\ge E_{\mathrm{FCI}}$. The **correlation energy**

$$
E_{\mathrm{corr}}=E_{\mathrm{FCI}}-E_{\mathrm{HF}}\le 0
$$

is the energy missing from the single-Slater-determinant approximation.
Returning to Exercise 2, the reported HF–FCI gap is the positive quantity
$E_{\mathrm{HF}}-E_{\mathrm{FCI}}=-E_{\mathrm{corr}}$, in Hartrees.
A smaller HF weight shows that the HF state captures less of the FCI ground
state, while a larger gap shows that HF misses more energy. These are two
different diagnostics of the single-determinant approximation; a weight is
dimensionless, whereas an energy gap is not.

A preparation method that adds the important Slater determinants and moves the state
toward the FCI ground state should lower the variational energy toward
$E_{\mathrm{FCI}}$.


![A correlated ansatz adds allowed Slater determinants between the HF reference and the complete FCI expansion.](images/hf-to-fci-correlation.svg)

To improve on the HF state, we need to add an **ansatz**, or a set of operators
that act on the HF state and mix in other Slater determinants. Thankfully,
chemistry constrains which Slater determinants an ansatz should mix.

A valid electronic state preserves the molecule's electron number and, when
appropriate, its spin and spatial symmetries. For example, $|1110\rangle$ is a
valid three-electron Slater determinant, but it lies outside the target two-electron
sector for H₂.

Nevertheless, finding a useful ansatz is hard and remains an open research
question. Some operator families are good candidates because they encode
chemical structure. For example, UCCSD supplies number-conserving single and
double excitations from occupied to unoccupied orbitals—moves that can mix
allowed Slater determinants without proposing states such as three-electron H₂.
Chemical insight can also motivate a small, selected set of operators.

Parameterizing an ansatz gives a circuit
$|\phi(\boldsymbol\theta)\rangle$. In [VQE](https://github.com/NVIDIA/cuda-q-academic/blob/main/quick-start-to-quantum/04_quick_start_to_quantum.ipynb), the circuit is prepared, its
energy $E(\boldsymbol\theta)=\langle\phi(\boldsymbol\theta)|H|\phi(\boldsymbol\theta)\rangle$
is measured, and a classical optimizer proposes new parameters. VQE therefore
searches the chosen family for a low-energy ground-state approximation; a
better operator family can help, but it does not make the parameter search
easy. The UCCSD-style circuit below can mix multiple allowed Slater determinants,
but its parameters must still be found.

![A UCCSD-style circuit begins with the Hartree-Fock reference and can create a correlated multi-Slater-determinant state.](images/uccsd-correlation-circuit.svg)

CUDA-Q Algorithms includes several state-preparation families beyond
`stateprep.uccsd`: generalized UCCSD (`stateprep.uccgsd`), paired
generalized doubles (`stateprep.upccgsd`), and a coupled-exchange-operator
ansatz (`stateprep.ceo`). More expressive families enlarge the set of
allowed correlated states, but usually add parameters and circuit cost.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 3 — optimize correlated H₂O trial states</h3>

<p>Answers to these questions are printed in the script’s output.</p>

<p>Run <code>03_h2o_vqe_ansatz_comparison.py</code>. It constructs a frozen-core, stretched-H₂O CAS(2e,3o) model and uses CUDA-Q Algorithms' <code>chemistry.qubit_hamiltonian</code> to spin-expand the active-space integrals and apply the Jordan–Wigner transformation. It then uses <code>stateprep.make_uccsd_operator_pool</code>, <code>stateprep.make_upccgsd_operator_pool</code>, and fixed-parameter UCC kernels to prepare candidates. CUDA-Q evaluates each VQE energy with <code>cudaq.observe</code>. Compare HF, UCCSD and UpCCGSD candidates from their initial parameters, and their COBYLA VQE optimizations (up to 300 objective evaluations). Read both tables to answer:</p>

<ol>
<li>Which Slater determinants beyond the HF determinant acquire weight in the UCCSD and UpCCGSD candidates? Recall that a determinant's weight is the squared magnitude of its coefficient.</li>
<li>For each ansatz, how does the optimized energy compare with its initial energy and the HF energy? Report the energy differences in Hartrees.</li>
<li>Does a lower energy always imply a higher ground-state fidelity? Use the candidates in this run to look for a counterexample.</li>
</ol>

<p>The simulator's exact energy expectation removes shot noise so that the ansatz and optimizer behavior are visible; the FCI state and fidelity remain small-model classical diagnostics.</p>

</div>

[Run example](exercise/03_h2o_vqe_ansatz_comparison.py)

## VQE as a teaching example and its limits at scale

VQE illustrates how a circuit can build a correlated state, but its measurement
and optimization costs can make larger problems impractical. State preparation
remains an active research problem.

Other approaches to preparing states for quantum algorithms include:

- Adiabatic state preparation.
- Quantum imaginary-time evolution (QITE).
- Preparing quantum circuits from matrix product states obtained with classical DMRG.
- Adaptive circuit construction, such as ADAPT-VQE.
- AI-assisted circuit generation, such as ADAPT-GQE.

## Key takeaways

- **State preparation affects the whole quantum algorithm.** The input state determines which energies phase estimation can reveal and which physical dynamics a simulation describes.
- **HF provides a useful baseline.** Correlated states combine multiple Slater determinants; CI weights and the HF–FCI energy gap help show what a single determinant misses.
- **CUDA-Q Algorithms supplies reusable building blocks.** In these exercises, `chemistry.qubit_hamiltonian` maps molecular integrals to a qubit Hamiltonian, while `stateprep` prepares HF references and supplies UCC operator pools for correlated circuits. These tools let us compare preparation strategies without rebuilding the chemistry-to-circuit workflow each time.
- **CUDA-Q evaluates the prepared circuits.** `cudaq.observe` connects each trial state to its energy, enabling the optimization loop. Exact FCI states provide small-model checks of fidelity and determinant weights.
- **A useful preparation balances accuracy and cost.** Compare energy, fidelity, circuit resources, and optimization effort. The tools support this comparison; choosing an effective state and preparing it efficiently remain central challenges.

<div class="challenge" style="background-color: #eadcff; border-left: 6px solid #7b2cbf; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Group project — AI-assisted scientific search for a ground-state preparation circuit</h3>

<p><strong>Challenge.</strong> Build and defend a ground-state preparation strategy for <strong>formaldehyde (CH₂O)</strong> in STO-3G. Use a CAS(4e,4o): freeze all canonical RHF orbitals below the two highest occupied orbitals, and retain those two occupied plus the two lowest virtual spatial orbitals. This is an eight-qubit, four-electron target. Your team receives <strong>no project starter files</strong>; learn the workflow from GSOpt, then build your own benchmark.</p>

<p><strong>Copyable XYZ geometry (Å).</strong></p>

<pre><code>4
formaldehyde, STO-3G, CAS(4e,4o)
C   0.000   0.000   0.000
O   0.000   0.000   1.208
H   0.942   0.000  -0.588
H  -0.942   0.000  -0.588</code></pre>

![Formaldehyde geometry and canonical RHF orbital ladder. The highlighted active space contains the two highest occupied and two lowest virtual spatial orbitals.](images/formaldehyde-cas-active-space.svg)

<h4>Project steps</h4>
<ul>
<li><strong>Learn:</strong> Clone <a href="https://github.com/bestquark/gsopt">GSOpt</a>, run one VQE example unchanged, and identify its method file, evaluator, score, and run log.</li>
<li><strong>Build a VQE baseline:</strong> Create your own CH₂O HF + VQE harness. Pin the geometry, active space, environment, seeds, score, and resource proxy before searching.</li>
<li><strong>Build a symmetry-verification gate:</strong> Create automated tests that every retained AI-proposed preparation must pass. At minimum, assert the CH₂O CAS(4e,4o) model specification (eight qubits and four active electrons) and—using the complete simulator statevector—zero probability outside the four-electron Slater-determinant sector. Include a deliberately particle-number-violating circuit that the test rejects. Select and test additional conserved symmetries, such as spin or spatial symmetry, when they are relevant to the preparation method or a retained claim.</li>
<li><strong>Explore beyond VQE:</strong> Use AI to research one other ground-state or state-preparation method represented in GSOpt or compatible with your environment—for example, a tensor-network method, DMRG, AFQMC, or an adaptive circuit-construction strategy. Explain why it is appropriate or inappropriate for this molecule, then build a small harness that tests it against your VQE baseline.</li>
<li><strong>Search scientifically:</strong> There is no cap on iterations. For each trial, record a hypothesis, one coherent change, the result, and a keep/reject decision. Stop using a pre-registered scientific criterion, not convenience alone.</li>
<li><strong>Use AI responsibly:</strong> AI may help research, design, code, and debug. The team must verify every retained claim and change; record the verification result for every retained AI-proposed circuit; and disclose prompts/tools/models in a sanitized log.</li>
</ul>

<h4>Deliverables and assessment</h4>
<ul>
<li><strong>Repository:</strong> your VQE harness, second-method harness, verification suite (including its deliberate failure case), complete log, baseline archive, and one command for each result.</li>
<li><strong>Report (3–4 pages):</strong> VQE baseline, second-method rationale and comparison, verification results and other resource/validity checks, one rejected trial, and limitations.</li>
<li><strong>Presentation (7 minutes):</strong> show the two methods, an evidence-based decision, what AI contributed, and what the team verified or rejected.</li>
</ul>

<table>
<thead><tr><th>Grading criterion</th><th>What to demonstrate</th></tr></thead>
<tbody>
<tr><td>Creativity of methods</td><td>Explore and justify new state-preparation or ground-state methods beyond VQE, then build a meaningful harness to test them.</td></tr>
<tr><td>Use of AI</td><td>Provide a clear AI-use log and explain where AI was most useful, where it failed or misled the team, and how the team verified its output.</td></tr>
<tr><td>Presentation and findings</td><td>Present a clear analysis of the state-preparation results, decisions, limitations, and what the team learned.</td></tr>
</tbody>
</table>

<p>A documented negative result can earn full credit. The best raw energy alone does not.</p>

</div>

## Bridge to Lesson 2

State preparation is part of an algorithm's cost and credibility argument. A
useful candidate balances physical structure, target overlap, circuit
complexity, and parameter-search effort. Lesson 2 holds the chosen input state
fixed and asks a separate question: how accurately can we implement the
evolution $e^{-iHt}$ needed for simulation or controlled evolution in QPE?
