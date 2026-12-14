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

# Block Encoding with a Linear Combination of Unitaries (LCU)

A Hamiltonian describes a quantum system’s energy. Many Hamiltonians can be written as a weighted sum of simple operations called *Pauli words*. Each Pauli word can act as a quantum gate, but their weighted sum generally cannot.

A *block encoding* gives a quantum circuit a way to use that sum. You’ll add extra qubits that label the Pauli words, use those labels to control which operations the circuit applies, and then recombine their effects. For an input state $|\psi\rangle$, the part of the output where all label qubits are zero contains $H|\psi\rangle/\alpha$, where $H$ is the Hamiltonian and $\alpha$ is a known scale factor. You’ll check this result in simulation and explore when a simpler circuit gives a good approximation.

> **Using a coding agent.** For the guided exercises, you can run the supplied scripts yourself or ask a coding agent to help you interpret the code and results. The open-ended AI coding project requires a coding agent. You choose what to test and verify its conclusions.

**What You Will Do:**

- Explore why each Pauli word in a Hamiltonian can act as a quantum gate, even when their weighted sum cannot.
- Use an interactive circuit to see how extra qubits let you combine those individual operations inside one larger circuit.
- Build a small example in CUDA-Q. Check that the amplitudes associated with the extra qubits being zero match what you predict from the Hamiltonian.
- Try leaving out terms with small weights. Compare how many gates you save with how much the Hamiltonian changes, then decide which simplifications are worth making.

**Prerequisites:**

- Basic Python and familiarity with quantum circuits, measurement, and Pauli operations.
- Familiarity with Hamiltonians and the distinction between Hermitian and unitary matrices. For an example of how a Hamiltonian governs a system’s dynamics, see [Hamiltonian Simulation with Product Formulas](../hamiltonian-simulation/lesson.md).

**Key Terminology:**

- Linear combination of unitaries (LCU)
- Block encoding
- Pauli string (Pauli word)
- Pauli coefficient
- Label register
- PREPARE–SELECT–UNPREPARE
- LCU normalization factor ($\alpha$)
- Postselection
- Coefficient threshold
- Truncation error

**CUDA-Q Syntax:**

- [`PauliLCU` and `encode_kernel()`](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html) build the encoding from weighted Pauli words and produce a circuit you can run.
- [`cudaq.get_state`](https://nvidia.github.io/cuda-quantum/latest/api/languages/python_api.html#cudaq.get_state) returns the simulated state of the label and system qubits.
- [`sim_utils.good_subspace`](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.sim_utils.good_subspace) extracts the amplitudes for which all label qubits are zero.
- [`cudaq.estimate_resources`](https://nvidia.github.io/cuda-quantum/latest/api/languages/python_api.html#cudaq.estimate_resources) reports the gate count and circuit depth for SELECT, the step that applies the operation chosen by each label.

**Running locally on a CPU?** In your terminal, run `export CUDAQ_DEFAULT_SIMULATOR=qpp-cpu` before starting Jupyter or running the exercise scripts.

### Optional Google Colab setup

Using local Jupyter or NVIDIA Brev? Skip both cells in this section and continue at **All environments — initialize the exercises**.

**In Colab:** Select a GPU runtime. Uncomment and run the first cell to install packages and download this lesson, then restart the session.

```python
## In a local Jupyter or Brev lesson folder, skip this cell.
# %pip install cudaq cudaq-algorithms numpy
# from urllib.request import urlretrieve
# from zipfile import ZipFile
# archive, _ = urlretrieve('https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip')
# folder = 'cuda-q-academic-main/qis-examples/lcu-block-encoding/'
# with ZipFile(archive) as repo:
#     if folder + 'lesson.md' not in repo.namelist():
#         raise FileNotFoundError(f'{folder} is missing from the public main branch.')
#     repo.extractall('/content', [name for name in repo.namelist() if name.startswith(folder)])
```

**After each Colab restart:** Uncomment and run these two lines to select the downloaded lesson folder. Then continue to the shared initialization cell.

```python
# import os
# os.chdir('/content/cuda-q-academic-main/qis-examples/lcu-block-encoding')
```

### All environments — initialize the exercises

Run the cell below once per kernel session, including after a restart. It defines `run_script`, which runs each exercise from its lesson folder.

```python
from pathlib import Path
import subprocess
import sys

lesson_dir = Path('lcu-block-encoding')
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

[Hamiltonian Simulation with Product Formulas](../hamiltonian-simulation/lesson.md) shows how to build circuits that approximate the evolution $e^{-iHt}$.
Some algorithms instead need access to $H$ itself inside a larger circuit.
Because a Hamiltonian is Hermitian but generally not unitary, it cannot
usually serve as a gate directly.

A **block encoding** solves this by using extra **ancilla** qubits to build a
larger unitary $U_H$ that contains a scaled copy, $H/\alpha$, in one ancilla
block. This provides **coherent access**: $U_H$ can remain part of a larger
quantum circuit, so its label ancillas can interfere with later operations
rather than being measured immediately.

The figure below summarizes the block-encoding idea that LCU will realize.

![A non-unitary Hamiltonian cannot be a circuit gate. A block-encoding unitary U_H on an added ancilla register contains H divided by alpha in its all-zero-ancilla block; remaining blocks make the whole matrix unitary.](images/block-encoding-overview.png)

The highlighted block is a **sub-block**, not generally a block-diagonal
factor. The other, usually off-diagonal blocks supply the remaining amplitudes
that make $U_H$ a valid unitary operation.

LCU constructs this block encoding from unitary building blocks, using the
Hamiltonian's coefficients to combine them.

---

## 2. Hamiltonians often arrive as non-unitary Pauli sums

Many physics models already describe a Hamiltonian as a sum of Pauli words,

$$
H=\sum_j h_jP_j,
$$

where a **Pauli word** $P_j$ is a tensor product of $I$, $X$, $Y$, and $Z$.


For example, fermion-to-qubit mappings such as Jordan-Wigner produce this
form. Every Pauli word is unitary, even though their weighted sum $H$ usually
is not.

The exercise below will solidify this idea with a simple toy model.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 1 — distinguish the sum from its Pauli words

Consider the deliberately small two-qubit Hamiltonian

$$
H_{\mathrm{demo}}=0.5Z_0+0.25Z_1-0.75X_0X_1.
$$

It is a sum of the three Pauli words $Z_0$, $Z_1$, and $X_0X_1$. In Jupyter, run the exercise cell below. In a terminal, open `qis-examples/lcu-block-encoding/` and run `python scripts/01_hamiltonian_is_not_gate.py`.

The NumPy demo constructs each unweighted Pauli word and their
coefficient-weighted sum $H_{\mathrm{demo}}$. It displays the Hamiltonian
and reports the unitary defect $\lVert M^\dagger M-I\rVert_F$ for each
Pauli word and for the sum. A zero defect means the matrix is unitary.

**Questions:**

1. Which Pauli words are unitary?
2. Why can each Pauli word be a circuit operation while this Hamiltonian cannot?

**Answers:** Answers to these questions are printed in the script’s output.

**Connection to Trotter products:** The issue here is that
$H_{\mathrm{demo}}^\dagger H_{\mathrm{demo}}\ne I$: a weighted sum of
unitary matrices need not be unitary, even when its terms commute.
By contrast, $e^{-itH}$ is unitary for Hermitian $H$ and real $t$.
In this example, $Z_0$ and $Z_1$ each fail to commute with $X_0X_1$;
that noncommutation introduces approximation error when replacing
$e^{-itH}$ with a product of individual term exponentials. See
[Hamiltonian Simulation with Product Formulas](../hamiltonian-simulation/lesson.md).

</td></tr></tbody></table>

[Exercise script](scripts/01_hamiltonian_is_not_gate.py)

```python
run_script("scripts/01_hamiltonian_is_not_gate.py")
```

---

## 3. LCU is a three-step procedure

LCU constructs a larger unitary circuit, $U_H$, whose all-zero label-ancilla
block applies a scaled copy of the Hamiltonian, $H/\alpha$, to the system. In
this lesson the Pauli coefficients are real: $h_j\in\mathbb{R}$. For

$$
H=\sum_j h_jP_j,\qquad
\alpha=\sum_j|h_j|,
$$

the number $\alpha$ is the sum of the absolute values of the Pauli
coefficients. For $H_{\mathrm{demo}}$, it is
$\alpha=|0.5|+|0.25|+|-0.75|=1.5$. Because
$\lVert H\rVert\leq\sum_j|h_j|=\alpha$, the scaled operator $H/\alpha$ is a
contraction: it cannot increase a state vector's norm. This allows it to
occupy a block of a larger unitary.

LCU adds an auxiliary **label register** whose basis states $|j\rangle$
identify the terms $h_jP_j$. For $M$ nonzero terms, the register needs at
least $M$ distinct labels, requiring $a=\lceil\log_2M\rceil$ ancillas for
$M>1$. Unused labels receive zero amplitude; the widget keeps two label
qubits for its four possible Pauli terms $I$, $X$, $Y$, and $Z$.

![A simple LCU circuit with a label register and a system register. PREPARE and UNPREPARE act on the label; SELECT is controlled by the label and applies a Pauli word to the system. An optional label measurement after UNPREPARE: an all-zero outcome identifies the H times psi over alpha system component.](images/lcu-three-steps-circuit.svg)

1. **PREPARE** puts the label register into a superposition, giving label
   $j$ amplitude $\sqrt{|h_j|/\alpha}$. Each part of the joint state
   associated with one label is called a **branch**.
2. **SELECT** acts on the system controlled by the label. For label $j$,
   it applies $U_j=\operatorname{sgn}(h_j)P_j$: the Pauli word, with a
   minus sign if its coefficient is negative. No measurement chooses a
   single term; the labels remain in superposition.
3. **UNPREPARE** reverses PREPARE on the label register. The contributions
   interfere so that the all-zero-label component is
   $H|\psi\rangle/\alpha$. Other labels carry the remaining amplitude.

After these three LCU operations, the joint label--system state is still a
superposition:

$$
U_H\bigl(|0^a\rangle\otimes|\psi\rangle\bigr)
= |0^a\rangle\otimes\frac{H|\psi\rangle}{\alpha}
  + \sum_{\ell\ne0^a}|\ell\rangle\otimes|\phi_\ell\rangle.
$$

The first term is the desired all-zero-label component. The sum contains one
term for every nonzero label value $\ell$; each $|\phi_\ell\rangle$ is the
associated system state. Those terms are not errors or discarded states, but
part of the larger state that keeps $U_H$ unitary.

Equivalently, the same fact can be written as an operator equation:

$$
(\langle 0^a|\otimes I)U_H(|0^a\rangle\otimes I)=\frac{H}{\alpha}.
$$

This equation says that projecting the label onto $|0^a\rangle$ selects
$H|\psi\rangle/\alpha$ for every input $|\psi\rangle$.

Measuring the label is an **optional postselection step**, not a fourth LCU
operation. For normalized input $|\psi\rangle$, an all-zero outcome has
probability $\lVert H|\psi\rangle\rVert^2/\alpha^2$ and conditionally leaves
the system in the normalized state proportional to $H|\psi\rangle$. A
statevector simulator can inspect the flagged component directly; on hardware,
the all-zero frequency tests that probability rather than fully verifying the
complex output state. Many algorithms leave the label coherent and reuse $U_H$
without measuring it.

For two encodings of **the same Hamiltonian**, a smaller $\alpha$ gives a
larger useful component $H|\psi\rangle/\alpha$. On a fixed input with nonzero
$H|\psi\rangle$, halving alpha multiplies the all-zero probability by four,
provided both normalizations give valid encodings. Successful postselection
produces the same normalized system state; the chance of obtaining it changes.
This benefit does not require truncation. If terms are removed to lower alpha,
the Hamiltonian also changes, and its approximation error must be checked.
Branch count and circuit cost remain separate considerations.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 2 — walk through the LCU widget

Open the [LCU Block Encoding widget](https://nvidia.github.io/cuda-q-academic/interactive_widgets/lcu-block-encoding.html).

Choose a favourite
one-qubit Pauli-sum Hamiltonian, including negative coefficients if you wish,
and then follow PREPARE, SELECT, and UNPREPARE in order. At UNPREPARE,
identify the all-zero-label component $H|0\rangle/\alpha$ and the other label
components that remain in the superposition. The final measurement view is
optional: use it to compare the predicted all-zero probability with the
postselected output.

</td></tr></tbody></table>

In the widget, SELECT applies a signed Pauli operation for each label.
More generally, the selected operation can be an entire unitary circuit:
change the orbital basis, apply a signed $Z$ or $ZZ$ operation, and undo
the basis change. The basis changes can use **Givens rotations**, each
mixing a pair of orbitals, for example, with chemistry problems.

[Double Factorization](../../chemistry-simulations/double-factorization/lesson.md) shows how to organize a molecular Hamiltonian into groups of terms that are simple
in different orbital bases. SELECT can share basis changes among terms
in the same group. We will compare the normalization $\alpha$ and number
of selected operations, while accounting for the rotations inside SELECT.

---

<a name="use-cuda-q-algorithms-to-build-lcu-kernels"></a>

## 4. Use CUDA-Q Algorithms to Build LCU Kernels

CUDA-Q Algorithms packages the complete PREPARE--SELECT--UNPREPARE construction
behind a few small APIs. Give `PauliLCU` a signed Pauli-term list and
it builds a block encoding of $H/\alpha$, exposes the normalization and register
sizes, and supplies a kernel that CUDA-Q can run. The resulting encoding can be
passed to downstream algorithms later, but this lesson uses it only to inspect
and verify the encoded block. See the official
[block-encoding guide](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html)
and [PauliLCU API reference](https://nvidia.github.io/cudaq-algorithms/api/python_api.html)
for the complete interface.



Simulator note: `cudaq.get_state(...)` and `sim_utils.good_subspace(...)` use
full statevector access. They inspect this small encoding in simulation; a
hardware experiment instead estimates quantities from measurement statistics.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 3 — verify a small encoding with PauliLCU

In Jupyter, run the exercise cell below. In a terminal, open `qis-examples/lcu-block-encoding/` and run `python scripts/03_lcu_algorithms.py` before reading the
implementation. The program uses the one-qubit Hamiltonian

$$
H=0.50I+0.75X-0.25Y+1.00Z,\qquad |\psi\rangle=|0\rangle,
\qquad \alpha=2.50.
$$

Read the three labeled parts of the program's output before opening the
implementation. Then use the output to make the following observations.

1. **A — constructs LCU encoding.** Record the object type, system-qubit
   count, label-ancilla count, and $\alpha$ reported after `PauliLCU(terms)`.
   Do those values make sense for the four terms shown above? Comment briefly.
2. **B — runs the LCU circuit.** Use `encoding.encode_kernel()` to obtain the
   PREPARE--SELECT--UNPREPARE kernel, then use `cudaq.get_state(...)` to run
   it. The program prints the resulting joint statevector for reference.
3. **C — extracts the target subspace.** Use the output from
   `good_subspace(...)` to compare the all-zero-label component with
   $H|\psi\rangle/\alpha$. What does the residual say about the encoded
   block, and how do the two reported probabilities describe the rest of the
   final state?

**Answers:** Answers to these questions are printed in the script’s output.

</td></tr></tbody></table>

[Exercise script](scripts/03_lcu_algorithms.py)

```python
run_script("scripts/03_lcu_algorithms.py")
```

The program prints the relevant API immediately before using it. Read the
output first, then read the matching A, B, or C section of the code to see how
the reported quantity was obtained.

### LCU Approximation

For large Hamiltonians, small coefficients can be candidates for a controlled
approximation, but removing them changes the modeled Hamiltonian. CUDA-Q can
truncate terms whose coefficient magnitudes are below a threshold $\epsilon$:

$$
H_\epsilon=\sum_{j:\,|h_j|\ge\epsilon}h_jP_j,
\qquad
\alpha_\epsilon=\sum_{j:\,|h_j|\ge\epsilon}|h_j|.
$$

This can reduce the number of label branches and the cost of SELECT, but it
encodes $H_\epsilon$ rather than the original $H$. Its operator-norm error is
at most the sum of the magnitudes of the removed coefficients; whether that
change is acceptable also depends on the observable or task. Exercise 4 makes
the accuracy--cost trade-off visible.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 4 — threshold a four-site Ising Hamiltonian

The model is an open, inhomogeneous transverse-field Ising chain:

$$
H=1.00X_0+0.80X_1+0.25X_2+0.08X_3
-0.90Z_0Z_1-0.30Z_1Z_2-0.06Z_2Z_3.
$$

In Jupyter, run the exercise cell below. In a terminal, open `qis-examples/lcu-block-encoding/` and run `python scripts/04_lcu_settings_lab.py`. It applies three
coefficient thresholds and reports removed Pauli terms, the error
$\lVert H-H_\epsilon\rVert_F$, and generic CUDA-Q resource counts for SELECT.

Answer the following based on the output:

1. Which terms are removed at each threshold, and at which threshold does
   the label register shrink?
2. Relative to $\epsilon=0$, how many SELECT and multi-qubit gates does each
   approximation save?
3. If the error budget is $\lVert H-H_\epsilon\rVert_F\leq0.5$, which
   supplied threshold would you choose? Explain the accuracy--cost trade-off.

**Answers:** Answers to these questions are printed in the script’s output.

</td></tr></tbody></table>

[Exercise script](scripts/04_lcu_settings_lab.py)

```python
run_script("scripts/04_lcu_settings_lab.py")
```

Unlike <code>Trotter.resources()</code>, the current
<code>PauliLCU</code> API has no LCU-specific resource-summary method. The
exercise uses generic <code>cudaq.estimate_resources(...)</code> on a kernel
containing SELECT. These are CUDA-Q controlled-gate counts and depths before a
hardware-specific or fault-tolerant decomposition, so use them to compare
settings consistently rather than as a physical-device prediction.

### Additional CUDA-Q Algorithms LCU functionality

These APIs become useful when adapting an LCU encoding for a project or a
research comparison:

- **Use a custom input state.** Pass a state-preparation kernel through
  <code>encode_kernel(state_prep=...)</code> when the system should begin in a
  state other than a basis state.
- **Customize the circuit.** <code>prepare_kernel()</code>,
  <code>unprepare_kernel()</code>, and <code>kernel_args</code> expose the
  encoding's built-in pieces and arguments. Use those when composing a custom
  PREPARE or SELECT construction, then check the resulting all-zero-label
  block against $H/\alpha$ after every change.
- **Study approximation choices.** Vary <code>coefficient_threshold</code> to
  compare accuracy, $\alpha$, and circuit cost. For a known constant energy
  shift, <code>include_identity=False</code> can omit the identity term when
  that shift is accounted for separately.

---

## 5. Key takeaways

- **Why LCU:** a Hamiltonian $H$ is generally not a gate, but later quantum
  algorithms need coherent access to it. LCU places $H/\alpha$ in the
  all-zero-label block of a larger unitary.
- **How LCU works:** PREPARE loads coefficient magnitudes into label-ancilla
  amplitudes; SELECT applies the corresponding signed Pauli word to the
  system; UNPREPARE recombines those branches so the zero label flags their
  weighted sum.
- **What CUDA-Q Algorithms adds:** <code>PauliLCU</code> builds an encoding
  from a signed Pauli Hamiltonian, while <code>encode_kernel()</code>,
  <code>cudaq.get_state(...)</code>, and <code>sim_utils.good_subspace(...)</code>
  let a program run and verify its all-zero-label component.

<table><tbody><tr><td align="left" bgcolor="#f4edf9" style="background-color: #f4edf9; color: #172016; border-left: 5px solid #8451a6; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟪 </span>Open-ended AI coding project — evaluate LCU block-encoding tradeoffs

<p><strong>Challenge.</strong> Begin with a paper-grounded reproduction of
Della Chiara, Nibbi, Shen, and Van Beeumen's
<a href="https://arxiv.org/abs/2507.20887"><em>Efficient LCU block encodings
through Dicke states preparation</em></a>. For the paper's open-boundary
one-dimensional Heisenberg Hamiltonian, implement conventional LCU and
FOQCS-LCU, then reproduce one clearly declared resource comparison or trend.
State the Hamiltonian parameters, system-size range, compilation path, and
resource metric used for the comparison.</p>

<h4>Project path</h4>
<ul>
<li><strong>Learn with AI:</strong> use a coding agent to help you read the paper and explain its main goal, the problem it addresses, and the central implementation ideas behind conventional LCU and FOQCS-LCU. Check important claims against the paper itself, and keep a short record of how AI helped your understanding.</li>
<li><strong>Plan:</strong> before writing the circuits, prepare an initial build plan: name the two implementations, the shared CUDA-Q interface, the Hamiltonian instances, compilation path, resource metrics, and the comparison you will make. Include a verification plan with specific tests, expected results or tolerances, and failure conditions. Separate correctness tests from resource measurements, use exact small-system checks where practical, and include a test that could invalidate your conclusion.</li>
<li><strong>Build:</strong> use the coding agent to help implement or test conventional LCU and FOQCS-LCU behind one CUDA-Q interface. The FOQCS construction should follow the paper's check-matrix representation and structured PREPARE circuit, and the implementation should realize the verification plan as a test suite.</li>
<li><strong>Explore:</strong> choose a focused, high-level question that may reveal when one approach is more useful than the other. For example, vary the system size or Hamiltonian structure, or examine a design choice in the implementation. State why the question is worth exploring and what evidence would answer it.</li>
<li><strong>Compare:</strong> compare the two full PREPARE--SELECT--UNPREPARE encodings under consistent compilation choices. Use evidence such as label-ancilla width, two-qubit-gate count, circuit depth, and verification results to show the tradeoffs. State a conclusion that the data could disprove.</li>
<li><strong>Extend:</strong> apply the approach to another system or Hamiltonian, or make and evaluate a further improvement to either implementation. Keep this extension clearly separate from the paper-grounded reproduction.</li>
</ul>

<h4>Deliverables</h4>
<ul>
<li>An initial build plan, including the verification plan, before implementation begins.</li>
<li>A reproducible repository with both implementations, the verification test suite, test results, and commands for the paper-grounded result.</li>
<li>A compact comparison table or plot that shows the tradeoffs between the two approaches and gives the compilation choices needed to interpret it.</li>
<li>A short report that explains how AI was used, reports the verification tests and their outcomes, distinguishes reproduction from extension, and states the result, evidence, and limitations.</li>
</ul>

</td></tr></tbody></table>

---

## 6. Grounding references

- [CUDA-Q Algorithms: Block encodings](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html): <code>PauliLCU</code>, the block-encoding contract, and PREPARE/SELECT/UNPREPARE.
- [CUDA-Q Algorithms: Quickstart](https://nvidia.github.io/cudaq-algorithms/examples_rst/getting_started.html): a worked <code>PauliLCU</code> workflow and validation examples.
- [CUDA-Q Algorithms: Block-encoding examples](https://nvidia.github.io/cudaq-algorithms/examples_rst/block_encodings.html): API walkthrough and the structured double-factorized comparison.
- [CUDA-Q Python API: <code>estimate_resources</code>](https://nvidia.github.io/cuda-quantum/latest/api/languages/python_api.html): generic gate and depth counting for a compiled CUDA-Q kernel.
- [Childs and Wiebe: Hamiltonian Simulation Using Linear Combinations of Unitary Operations](https://arxiv.org/abs/1202.5822): the ancilla-controlled LCU construction.
- [Della Chiara, Nibbi, Shen, and Van Beeumen: Efficient LCU block encodings through Dicke states preparation](https://arxiv.org/abs/2507.20887): the FOQCS-LCU endpoint and its structured PREPARE construction.
