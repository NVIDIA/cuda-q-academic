<!--
---
jupyter:
  jupytext:
    text_representation:
      extension: .md
      format_name: markdown
  kernelspec:
    display_name: Python 3 (ipykernel)
    language: python
    name: python3
---
-->

<!--
```python
# SPDX-License-Identifier: Apache-2.0 AND CC-BY-NC-4.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
```
-->

# State Preparation for Molecular Ground States

How can you tell whether a circuit prepares a good approximation to a molecule’s ground state? For a small molecule, you can check both how close the energy is to the ground-state energy and how much the prepared state overlaps the ground state. You’ll use both checks to see what a simple Hartree–Fock state captures and what a more flexible circuit can improve.

> **Using a coding agent.** For the guided exercises, you can run the supplied scripts yourself or ask a coding agent to help you interpret the code and results. The open-ended AI coding project requires a coding agent. You choose what to test and verify its conclusions.

**What You Will Do:**

- Use ground-state fidelity to predict the probability that ideal quantum phase estimation returns the ground-state energy.
- Compare hydrogen (H₂) and stretched water (H₂O) to see how well a single Hartree–Fock configuration describes each ground state.
- Optimize two trial circuits for stretched H₂O. Compare their energies and the weights of their electron configurations with the exact ground state of the chosen molecular model.

**Prerequisites:**

- Basic Python, familiarity with qubits, gates, and measurement, and the ability to read state-vector notation. The lesson introduces the chemistry concepts as you need them.

**Key Terminology:**

- Hamiltonian
- Ground state
- Ground-state fidelity
- Hartree–Fock state
- Slater determinant
- Full configuration interaction (FCI)
- Correlation energy
- Active space
- Ansatz
- VQE (Variational Quantum Eigensolver)
- UCCSD (Unitary Coupled Cluster with Singles and Doubles)

**CUDA-Q Syntax:**

- [`chemistry.qubit_hamiltonian`](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.chemistry.qubit_hamiltonian) maps molecular integrals to a qubit Hamiltonian.
- [`stateprep.hartree_fock`](https://nvidia.github.io/cudaq-algorithms/guide/state_prep.html#hartree-fock-references-and-fixed-parameter-ucc) prepares the closed-shell reference state used in both exercises.
- The `stateprep` [`make_uccsd_operator_pool` and `make_upccgsd_operator_pool` functions](https://nvidia.github.io/cudaq-algorithms/guide/state_prep.html) build the two sets of excitation operators used to construct the trial circuits.
- [`cudaq.observe`](https://nvidia.github.io/cuda-quantum/latest/api/languages/python_api.html#cudaq.observe) evaluates the energy of each prepared state.

**Running locally on a CPU?** In your terminal, run `export CUDAQ_DEFAULT_SIMULATOR=qpp-cpu` before starting Jupyter or running the exercise scripts.

### Optional Google Colab setup

Using local Jupyter or NVIDIA Brev? Skip both cells in this section and continue at **All environments — initialize the exercises**.

**In Colab:** Select a GPU runtime. Uncomment and run the first cell to install packages and download this lesson, then restart the session.

```python
## In a local Jupyter or Brev lesson folder, skip this cell.
# %pip install cudaq cudaq-algorithms numpy pyscf
# from urllib.request import urlretrieve
# from zipfile import ZipFile
# archive, _ = urlretrieve('https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip')
# folder = 'cuda-q-academic-main/chemistry-simulations/state-preparation/'
# with ZipFile(archive) as repo:
#     if folder + 'lesson.md' not in repo.namelist():
#         raise FileNotFoundError(f'{folder} is missing from the public main branch.')
#     repo.extractall('/content', [name for name in repo.namelist() if name.startswith(folder)])
```

**After each Colab restart:** Uncomment and run these two lines to select the downloaded lesson folder. Then continue to the shared initialization cell.

```python
# import os
# os.chdir('/content/cuda-q-academic-main/chemistry-simulations/state-preparation')
```

### All environments — initialize the exercises

Run the cell below once per kernel session, including after a restart. It defines `run_script`, which runs each exercise from its lesson folder.

```python
from pathlib import Path
import subprocess
import sys

lesson_dir = Path('state-preparation')
if not lesson_dir.is_dir():
    lesson_dir = Path('.')
if not (lesson_dir / 'scripts').is_dir():
    raise FileNotFoundError('Open the notebook in its module or start the kernel in the lesson folder.')

def run_script(path):
    """Show the script's output in this cell and raise if the exercise fails."""
    command = [sys.executable, '-u', path]
    with subprocess.Popen(command, cwd=lesson_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
        for line in process.stdout:
            print(line, end='', flush=True)
        if process.wait() != 0:
            raise subprocess.CalledProcessError(process.returncode, command)
```

---

## 1. Motivation

Many quantum algorithms depend on preparing a useful input state efficiently. An
arbitrary $n$-qubit state generally requires exponentially many parameters,
so efficient preparation relies on physical or algorithmic structure. A
correlated molecular state, probability distribution, or encoded dataset may
require substantial circuit depth or classical preprocessing.

![Three example problems that need state prep: quantum phase estimation for molecular eigenenergies, Hamiltonian simulation for physical dynamics, and quantum amplitude estimation for financial expected values.](images/state-preparation-algorithms.png)

Each algorithm in the figure starts from a state prepared for its task.

---

## 2. Assessing a prepared state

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

A **Hamiltonian** $H$ is the operator that represents the total energy of a
quantum system and governs how an isolated system evolves over time. Its terms
reflect the physics we choose to model. A model of a magnet might describe how
neighboring spins interact. For a molecule with fixed nuclei, the electronic
Hamiltonian includes the electrons’ kinetic energy, their attraction to the
nuclei, and their repulsion from one another. A **ground state** of $H$ is a
state with the lowest energy that $H$ allows.

Suppose our goal is to find that lowest energy, $E_0$, using
[quantum phase estimation (QPE)](https://github.com/NVIDIA/cuda-q-academic/blob/main/chemistry-simulations/qpe.ipynb).
Suppose the ground state $|\psi_0\rangle$ is unique and the phase measurement resolves its energy exactly, separately from all other energies. Then ideal QPE returns $E_0$ with probability

$$
P(\text{QPE returns }E_0)=|\langle\psi_0|\phi\rangle|^2=F_0.
$$

In other words, the ground-state fidelity of the input is the chance that QPE
returns the ground-state energy under these assumptions. With a finite phase register, even a single eigenstate can give a spread of nearby estimates. QPE can refine the energy of
amplitude already present in the input, but it cannot create missing
ground-state amplitude.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 1 — match a one-qubit unitary

<p>Open CUDA-Q Academic's <a href="https://nvidia.github.io/cuda-q-academic/ai-for-quantum/widgets/unitary_widget.html">Unitary Circuit Synthesis widget</a> (titled <em>Quantum Unitary Matching</em> on its page). Use the available gates to match a target single-qubit unitary, then compare your unitary on the computational, X-basis, and Y-basis inputs. A circuit that acts correctly on one input need not implement the intended operation on every state. Reflect on the contrast: this widget works in a tiny one-qubit space, while an unconstrained <em>n</em>-qubit state or unitary has exponentially many degrees of freedom. Efficient state preparation needs physical or algorithmic structure.</p>

</td></tr></tbody></table>

---

## 3. Preparing a simple molecular initial state: Hartree–Fock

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


<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 2 — establish the Hartree–Fock baseline

<p>Answers to these questions are printed in the script’s output.</p>

<p>In Jupyter, run the exercise cell below. In a terminal, open <code>chemistry-simulations/state-preparation/</code> and run <code>python scripts/02_hartree_fock_reference.py</code>. It maps H₂/STO-3G integrals with CUDA-Q Algorithms' <code>chemistry.qubit_hamiltonian</code>. The HF reference is prepared with <code>stateprep.hartree_fock</code>, and CUDA-Q's <code>cudaq.observe</code> evaluates its energy. Compare the printed results for H₂ and stretched H₂O.</p>

<ol>
<li>How far above the ground-state reference energy is the HF energy for each molecule, in Hartrees?</li>
<li>Which molecule has the larger energy difference?</li>
<li>In each table's <code>weight</code> column, is the first entry close to 1, and do any other rows have nonzero entries?</li>
<li>For which molecule is the first entry in the <code>weight</code> column smaller?</li>
</ol>

<p>You do not need to interpret <code>CI coefficient</code> or <code>weight</code> yet—just note the numerical pattern. The next section explains what these columns mean and how they help us assess the HF state.</p>

</td></tr></tbody></table>

[Exercise script](scripts/02_hartree_fock_reference.py)

```python
run_script("scripts/02_hartree_fock_reference.py")
```

---

## 4. Building correlated states with quantum circuits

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

If a trial circuit can still prepare HF, adding more determinants can lower the minimum energy available to the optimizer. Energy and fidelity measure different things: the energy also depends on which excited states contribute.

![In minimal-basis H₂, mixing the doubly excited determinant with the HF reference preserves the ground state’s parity and can lower the energy.](images/hf-to-fci-correlation.svg)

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

![A general particle-number-preserving UCCSD-style circuit can mix singly excited determinants into the HF reference. A symmetry-adapted circuit would further restrict the allowed excitations.](images/uccsd-correlation-circuit.svg)

CUDA-Q Algorithms includes several state-preparation families beyond
`stateprep.uccsd`: generalized UCCSD (`stateprep.uccgsd`), paired
generalized doubles (`stateprep.upccgsd`), and a coupled-exchange-operator
ansatz (`stateprep.ceo`). More expressive families enlarge the set of
allowed correlated states, but usually add parameters and circuit cost.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 3 — optimize correlated H₂O trial states

<p>Answers to these questions are printed in the script’s output.</p>

<p>In Jupyter, run the exercise cell below. In a terminal, open <code>chemistry-simulations/state-preparation/</code> and run <code>python scripts/03_h2o_vqe_ansatz_comparison.py</code>. It constructs a frozen-core, stretched-H₂O CAS(2e,3o) model and uses CUDA-Q Algorithms' <code>chemistry.qubit_hamiltonian</code> to spin-expand the active-space integrals and apply the Jordan–Wigner transformation. It then builds UCCSD and UpCCGSD operator pools and uses fixed-parameter UCC kernels to prepare candidates. CUDA-Q evaluates each VQE energy with <code>cudaq.observe</code>. Compare HF, UCCSD and UpCCGSD candidates from their initial parameters, and their COBYLA VQE optimizations (up to 300 objective evaluations). Read both tables to answer:</p>

<ol>
<li>Which Slater determinants beyond the HF determinant acquire weight in the UCCSD and UpCCGSD candidates? Recall that a determinant's weight is the squared magnitude of its coefficient.</li>
<li>For each ansatz, how does the optimized energy compare with its initial energy and the HF energy? Report the energy differences in Hartrees.</li>
<li>Does a lower energy always imply a higher ground-state fidelity? Use the candidates in this run to look for a counterexample.</li>
</ol>

<p>The simulator's exact energy expectation removes shot noise so that the ansatz and optimizer behavior are visible; the FCI state and fidelity remain small-model classical diagnostics.</p>

</td></tr></tbody></table>

[Exercise script](scripts/03_h2o_vqe_ansatz_comparison.py)

```python
run_script("scripts/03_h2o_vqe_ansatz_comparison.py")
```

---

## 5. VQE as a teaching example and its limits at scale

VQE illustrates how a circuit can build a correlated state, but its measurement
and optimization costs can make larger problems impractical. State preparation
remains an active research problem.

Other approaches to preparing states for quantum algorithms include:

- Adiabatic state preparation.
- Quantum imaginary-time evolution (QITE).
- Preparing quantum circuits from matrix product states obtained with classical DMRG.
- Adaptive circuit construction, such as ADAPT-VQE.
- AI-assisted circuit generation, such as ADAPT-GQE.

---

## 6. Key takeaways

- **State preparation affects the whole quantum algorithm.** The input state determines which energies phase estimation can reveal and which physical dynamics a simulation describes.
- **HF provides a useful baseline.** Correlated states combine multiple Slater determinants; CI weights and the HF–FCI energy gap help show what a single determinant misses.
- **CUDA-Q Algorithms supplies reusable building blocks.** In these exercises, `chemistry.qubit_hamiltonian` maps molecular integrals to a qubit Hamiltonian, while `stateprep` prepares HF references and supplies UCC operator pools for correlated circuits. These tools let us compare preparation strategies without rebuilding the chemistry-to-circuit workflow each time.
- **CUDA-Q evaluates the prepared circuits.** `cudaq.observe` connects each trial state to its energy, enabling the optimization loop. Exact FCI states provide small-model checks of fidelity and determinant weights.
- **A useful preparation balances accuracy and cost.** Compare energy, fidelity, circuit resources, and optimization effort. The tools support this comparison; choosing an effective state and preparing it efficiently remain central challenges.

<table><tbody><tr><td align="left" bgcolor="#f4edf9" style="background-color: #f4edf9; color: #172016; border-left: 5px solid #8451a6; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟪 </span>Open-ended AI coding project — AI-assisted scientific search for a ground-state preparation circuit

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
<li><strong>Explore beyond VQE:</strong> Use a coding agent to research one other ground-state or state-preparation method represented in GSOpt or compatible with your environment—for example, a tensor-network method, DMRG, AFQMC, or an adaptive circuit-construction strategy. Explain why it is appropriate or inappropriate for this molecule, then build a small harness that tests it against your VQE baseline.</li>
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

</td></tr></tbody></table>

---

## 7. From state preparation to time evolution

State preparation is part of an algorithm's cost and credibility argument. A
useful candidate balances physical structure, target overlap, circuit
complexity, and parameter-search effort. Once the input state is fixed, how
accurately can a circuit implement the evolution $e^{-iHt}$ needed for simulation
or controlled evolution in QPE? [Hamiltonian Simulation with Product Formulas](../../qis-examples/hamiltonian-simulation/lesson.md) explores this question.
