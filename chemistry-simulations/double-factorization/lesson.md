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

# Double Factorization of Molecular Hamiltonians

Describing how electrons repel one another in a molecule can require a long list of numbers. **Double factorization** is a family of techniques that rewrites this information as a collection of simpler pieces. Using that structure can potentially reduce the resources required to run a quantum chemistry algorithm. With small hydrogen molecules as examples, you’ll explore when that structure is useful and how accurately you can predict the ground-state energy if you keep fewer pieces.

> **Using a coding agent.** For the guided exercises, you can run the supplied scripts yourself or ask a coding agent to help you interpret the code and results. The open-ended AI coding project requires a coding agent. You choose what to test and verify its conclusions.

**What You Will Do:**

- Use an interactive example to take apart the electron interaction in H₂, put the pieces back together, and check that you recover the original values.
- For a chain of four hydrogen atoms, give two approximation methods the same number of pieces. Compare how closely each reproduces the interactions and the ground-state energy.
- Encode the same approximate Hamiltonian two ways. Compare how many operations each circuit must choose among and which extra rotations it needs.
- Remove one term at a time from a small Hamiltonian. Test whether dropping the term with the smallest weight causes the smallest change in the energy of a prepared state.

**Prerequisites:**

- Basic Python, quantum circuits, and matrix algebra, including eigenvalues and changes of basis.
- Familiarity with Pauli words and how a circuit can encode their weighted sum. For a worked example, see [Block Encoding with a Linear Combination of Unitaries](../../qis-examples/lcu-block-encoding/lesson.md).

**Key Terminology:**

- Electron-repulsion integral (ERI)
- Double factorization
- Orbital rotation
- Factorization leaf
- Core matrix
- Explicit double factorization (X-DF)
- Compressed double factorization (C-DF)
- Reconstruction error
- Ground-state energy shift
- Block encoding
- LCU normalization factor ($\alpha$)

**CUDA-Q Syntax:**

The exercises import the `double_factorization` module from `cudaq_algorithms` as `df`.

- [`explicit_double_factorization`](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.double_factorization.explicit_double_factorization) computes the factors you’ll inspect in the H₂ example.
- [`compressed_double_factorization`](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.double_factorization.compressed_double_factorization) fits the electron-repulsion data using a chosen number of pieces.
- [`reconstruct_eri`](https://nvidia.github.io/cudaq-algorithms/guide/preprocessing.html#api) rebuilds the electron-repulsion data so you can compare it with the original.
- [`PauliLCU`](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html) builds a block encoding from weighted Pauli words for comparison with the encoding that uses the factors directly.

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
# folder = 'cuda-q-academic-main/chemistry-simulations/double-factorization/'
# with ZipFile(archive) as repo:
#     if folder + 'lesson.md' not in repo.namelist():
#         raise FileNotFoundError(f'{folder} is missing from the public main branch.')
#     repo.extractall('/content', [name for name in repo.namelist() if name.startswith(folder)])
```

**After each Colab restart:** Uncomment and run these two lines to select the downloaded lesson folder. Then continue to the shared initialization cell.

```python
# import os
# os.chdir('/content/cuda-q-academic-main/chemistry-simulations/double-factorization')
```

### All environments — initialize the exercises

Run the cell below once per kernel session, including after a restart. It defines `run_script`, which runs each exercise from its lesson folder.

```python
from pathlib import Path
import subprocess
import sys

lesson_dir = Path('double-factorization')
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

The difficult part of a molecular Hamiltonian is usually the interaction
between pairs of electrons. In an orbital basis, that interaction is described
by a four-index array of electron-repulsion integrals (ERIs), $(pq|rs)$.
For $N$ spatial orbitals, the array has $O(N^4)$ entries. After spin
expansion and a fermion-to-qubit mapping, it can become a long flat list of
Pauli terms to measure, select, or simulate.
Here **flat** means one expanded list of Pauli words in the computational
basis, without retaining the orbital-frame groups that produced them.

The $O(N^4)$ ERI list is not arbitrary. It comes from pairwise Coulomb
interactions, which impose correlated structure among orbital pairs.

The figure below shows how double factorization rewrites the four-index ERI tensor as a collection of rotated orbital
frames instead of treating the ERIs as a flat list. The exact re-expression
does not change the molecule, basis, active space, or number of system qubits.
Keeping only the important frames is the optional approximation that creates an
accuracy-cost tradeoff.

![A four-index ERI tensor re-expressed as a sum of orbital rotations, diagonal leaf data, and inverse rotations.](images/df_simple.png)

CUDA-Q Algorithms provides APIs for these sorts of factorizations because they could be useful in a number of different fault-tolerant applications.

---

## 2. The hard part: electron-repulsion integrals

Electronic structure theory generally uses real spatial orbitals, each of which supplies two spin orbitals when spin is included. The ERIs use chemist notation $(pq|rs)$, defined below.

With the nuclei fixed, the electronic Hamiltonian has two broad pieces:

$$
H = H_\mathrm{one} + H_\mathrm{two}.
$$

The one-electron part contains an electron's kinetic energy and attraction to
the nuclei. Its coefficients form a two-index matrix, $h_{pq}$. The
two-electron part is harder because it couples the positions of two electrons;
its coefficients are the ERIs:

$$
(pq|rs)
= \iint
\phi_p(\mathbf r_1)\phi_q(\mathbf r_1)
\frac{1}{|\mathbf r_1-\mathbf r_2|}
\phi_r(\mathbf r_2)\phi_s(\mathbf r_2)
\,d\mathbf r_1\,d\mathbf r_2.
$$

Read this as the Coulomb interaction between two **orbital-pair densities**:
$\phi_p\phi_q$ at the first electron coordinate and $\phi_r\phi_s$ at the
second. The four labels do not mean four physical electrons; they say which
two orbitals describe each member of one interacting electron pair. The
two-electron Hamiltonian is assembled from every such coefficient.

We talk about factoring the ERIs because their tensor is much larger:

| Hamiltonian contribution | Coefficients in an $N$-orbital basis | Structure to exploit |
|---|---:|---|
| One-electron terms | $h_{pq}$: $O(N^2)$ | A single matrix |
| Electron-electron repulsion | $(pq\mid rs)$: $O(N^4)$ | A four-index tensor |

Real-orbital ERIs have useful permutation symmetries, so not every stored
entry is independent. But the two-electron contribution is still the large,
structured object that dominates this representation problem. The exact
fermionic index ordering, spin expansion, and Jordan–Wigner transformation are
handled by <code>chemistry.qubit_hamiltonian</code> within CUDA-Q Algorithms.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 1 — inspect the default Jordan–Wigner Hamiltonian

In Jupyter, run the exercise cell below. In a terminal, open `chemistry-simulations/double-factorization/` and run

<pre><code>python scripts/01_jordan_wigner_hamiltonian.py</code></pre>

<p>The script prints
the full unfactored H<sub>2</sub> list—<code>h<sub>pq</sub></code>, ERIs, and
Jordan–Wigner Pauli words—then a compact H<sub>2</sub>/H<sub>4</sub>/H<sub>2</sub>O
count table.</p>

<ol>
  <li>H<sub>2</sub> has eight nonzero ERI entries. How many distinct displayed ERI numbers are there? Identify one value that repeats.</li>
  <li>Compare H<sub>2</sub> and H<sub>2</sub>O in the table. How many ERI terms and JW Pauli words does each have?</li>
  <li>Why do exact repeated ERI values help, but fail to solve the growth problem on their own?</li>
</ol>
<p>Answers to these questions are printed in the script’s output.</p>

</td></tr></tbody></table>

[Exercise script](scripts/01_jordan_wigner_hamiltonian.py)

```python
run_script("scripts/01_jordan_wigner_hamiltonian.py")
```

---

## 3. What is double factorization?

Double factorization replaces the four-index ERI tensor with a collection of
smaller matrices. The first stage separates the electron interaction into
**leaves**; the second finds an **orbital frame** in which each leaf is
diagonal. Keeping all factors preserves the original ERIs; keeping fewer can
give a more compact approximation. The approximation signs in the diagram cover truncated and compressed factorizations.

![Workflow from four-index ERIs to an ERI supermatrix, symmetric leaves, and orbital rotations with diagonal leaf data.](images/double_factorization_workflow.png)

**Stage 1 — factor the interaction into leaves.** Treat each orbital pair
as one compound index: $(pq)$ labels a row and $(rs)$ a column. This reshapes
the ERIs into the $N^2\times N^2$ **ERI supermatrix**
$G_{(pq),(rs)}=(pq|rs)$. For example, ordering the pairs as
$(00),(01),(02),\ldots,(10),\ldots$ gives:

$$
G =
\begin{array}{c|ccccc}
       & 00 & 01 & 02 & \cdots & rs \\ \hline
00     & (00|00) & (00|01) & (00|02) & \cdots & (00|rs) \\
01     & (01|00) & (01|01) & (01|02) & \cdots & (01|rs) \\
02     & (02|00) & (02|01) & (02|02) & \cdots & (02|rs) \\
\vdots & \vdots  & \vdots  & \vdots  & \ddots & \vdots  \\
pq     & (pq|00) & (pq|01) & (pq|02) & \cdots & (pq|rs)
\end{array}.
$$

Here $00$ means the orbital pair $(p,q)=(0,0)$, not the qubit state
$\lvert 00\rangle$. Reshaping only rearranges the entries; it does not
compress them. The widget and Exercise 3 use this same pair ordering.

Next, factor the supermatrix. For real-orbital ERIs, its factors can be
reshaped into symmetric $N\times N$ matrices $L^t$, called **leaves**:

$$
(pq|rs) = \sum_t L^t_{pq}L^t_{rs}.
$$

The label $t$ counts leaves. Each leaf contributes a product of two entries,
and summing those products reconstructs any requested ERI.

**Stage 2 — diagonalize each leaf.** Each symmetric leaf has its own
orthogonal matrix $U^t$ and eigenvalues $\gamma^t$:

$$
L^t = U^t\operatorname{diag}(\gamma^t)(U^t)^T.
$$

The columns of $U^t$ define the leaf's **orbital frame**: a new basis made
by mixing the original orbitals. In that basis the leaf is diagonal.
Collecting the products of its eigenvalues into a **core**,
$Z^t_{kl}=\gamma^t_k\gamma^t_l$, gives:

$$
(pq|rs) =
\sum_{t,k,l} U^t_{pk}U^t_{qk}\,Z^t_{kl}\,U^t_{rl}U^t_{sl}.
$$

Here $k,l$ label orbitals in frame $t$. The core $Z^t$ holds the interaction
weights in that frame; it is a numerical matrix, not a Pauli-$Z$ operator.

This direct construction is **explicit double factorization (X-DF)**. Each
nonzero core is rank one, and retaining all factors reproduces the ERIs to
numerical precision.

Why are these frames useful for circuits? Within a frame, the associated
interaction uses orbital occupations. For a spin orbital $j$, Jordan–Wigner
maps $n_j=a_j^\dagger a_j$ to $(I-Z_j)/2$, so occupation terms become diagonal
Pauli terms. Changing orbital frames uses **Givens rotations**, each mixing two
orbitals by one angle. In a Trotter simulation, the circuit can enter each leaf’s frame, apply
occupation-dependent phases, and rotate back. The structured LCU encoding
later in this lesson also uses these orbital frames. [Motta et al., *Low rank representations for quantum simulation of electronic structure*](https://arxiv.org/abs/1808.02625)

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 2 — explore double factorization for H₂

<p>Open the <a href="https://nvidia.github.io/cuda-q-academic/chemistry-simulations/Images/double-factorization-explorer.html">Double Factorization Explorer</a>. It uses the same H<sub>2</sub>/STO-3G restricted-Hartree--Fock model as Exercise 1, with an H--H separation of 1.4 Bohr and values rounded to six decimal places. Work through the four steps. Reshape the ERIs into the supermatrix, construct its leaves, and find a diagonal basis for each leaf. Step 3 shows how those rotations can be used in a Trotter simulation. In Step 4, build the cores and reconstruct the ERIs. Do each drag-and-drop or slider step before using <strong>Show the answer</strong>.</p>

</td></tr></tbody></table>

---

## 4. Double factorization in CUDA-Q Algorithms

**Explicit double factorization (X-DF)** is the direct two-stage
factorization: it first expresses the ERI supermatrix as symmetric leaves,
then diagonalizes each leaf into an orbital rotation and a rank-one core. At
full numerical rank, it is an exact re-expression of the finite-basis ERIs.

See the CUDA-Q Algorithms [X-DF guide](https://nvidia.github.io/cudaq-algorithms/guide/preprocessing.html#x-df-vs-c-df)
and the [double-factorization API reference](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.double_factorization.explicit_double_factorization)
for the complete options and return objects.

The widget performs double factorization one move at a time. CUDA-Q Algorithms
does the same work with a short preprocessing sequence:

<pre>
chemistry.from_pyscf(mean_field) → one_body, eri, nuclear_repulsion
df.explicit_double_factorization(eri) → leaf_rotations Uᵗ, leaf_cores Zᵗ
df.reconstruct_eri(factorization) → reconstructed ERIs
df.factorization_error(eri, factorization) → residual
</pre>

The **ERI residual** is the absolute Frobenius norm of the reconstruction
error: subtract every reconstructed integral from its original value, square
the differences, add them, and take the square root.

$$
r_{\mathrm{ERI}}=
\sqrt{\sum_{pqrs}|(pq|rs)-\widetilde{(pq|rs)}|^2}.
$$


For a normal PySCF workflow, <code>chemistry.from_pyscf</code> takes a
converged restricted mean field and returns the real, spatial-orbital ERIs in
the chemist notation that X-DF expects. Exercise 3 instead uses a small, fixed
H<sub>2</sub> tensor so that every factorization matrix is easy to inspect;
Exercise 4 uses the PySCF route directly.

The first factorization is selectable. X-DF defaults to a rank-revealing
pivoted-Cholesky factorization.
Exercise 3 sets <code>first_factorization</code> to <code>"eigendecomposition"</code> to use a symmetric eigendecomposition. At full
rank, both reproduce the ERIs to numerical precision, although their
intermediate leaves can differ. The same API accepts
<code>backend="cupy"</code> for GPU-accelerated linear algebra or
<code>backend="numpy"</code> as a CPU fallback.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 3 — inspect an X-DF factorization with CUDA-Q Algorithms

In Jupyter, run the exercise cell below. In a terminal, open `chemistry-simulations/double-factorization/` and run

<pre><code>python scripts/03_widget_api_factorization.py</code></pre>

<p>The script builds
the same six-decimal H<sub>2</sub> ERI tensor used by the explorer, calls
<code>explicit_double_factorization</code>, and checks the reconstructed ERIs
with <code>reconstruct_eri</code> and <code>factorization_error</code>. For
each leaf, it prints the leaf matrix <em>L<sup>t</sup></em>, orbital rotation
<em>U<sup>t</sup></em>, and core <em>Z<sup>t</sup></em> in labeled tables.</p>

<ol>
  <li>How many nonzero leaves does the API find? Inspect the <em>L<sup>t</sup></em>, <em>U<sup>t</sup></em>, and <em>Z<sup>t</sup></em> matrices for one leaf.</li>
  <li>Confirm that the reconstruction residual is below <code>1e-12</code>.</li>
  <li>Which leaf matrix <em>L<sup>t</sup></em> is not already diagonal in the original orbital basis? Identify its off-diagonal entries.</li>
</ol>
<p>Answers to these questions are printed in the script’s output.</p>

</td></tr></tbody></table>

[Exercise script](scripts/03_widget_api_factorization.py)

```python
run_script("scripts/03_widget_api_factorization.py")
```

The [LCU block encoding example](../../qis-examples/lcu-block-encoding/lesson.md) encodes a flat list of Pauli words. A **direct DF encoding**
instead keeps groups of terms in their orbital frames. Inside SELECT, Givens
rotations change the basis so selected Z or ZZ terms act in the appropriate
frame. Terms in the same frame share these basis changes.

We now separate two choices:

- **Approximation — Exercise 4:** how accurately can fewer leaves represent
  the original Hamiltonian? Compare leaf counts, ERI and energy errors, and
  the Pauli-word counts of the original and approximate Hamiltonians.
- **Encoding — Exercise 5:** how should we encode one C-DF approximation?
  Expand it into Pauli words, or retain its DF structure?

---

## 5. Approximating X-DF and C-DF in CUDA-Q Algorithms

Start with the simplest approximation path:
<code>df.explicit_double_factorization</code>. With a full numerical rank,
X-DF is an exact re-expression of the finite-basis ERI tensor. Approximation
enters through either of two independent controls:

1. <code>threshold</code> is the stopping threshold for the rank-revealing
   first factorization. A larger value stops earlier, retaining fewer leaves.
2. <code>max_num_leaves</code> is a hard cap. Keeping
   <code>threshold=0</code> while varying this cap isolates a fixed leaf budget
   from the threshold criterion.

![X-DF truncates a factorization by thresholding leaves or modes, while C-DF fixes a leaf count and optimizes orbital rotations and cores.](images/xdf_vs_cdf.png)

The figure shows where X-DF can discard information: <code>threshold</code> can remove leaves and <code>second_factor_threshold</code> can remove modes within a leaf. Compressed double factorization (C-DF) fixes a leaf budget first, then
uses <code>compressed_double_factorization</code> with <code>num_leaves=T</code> to
optimize the orbital rotations and solve for general symmetric cores.

This flexibility targets a smaller ERI residual at the same leaf count;
it does not directly minimize energy error or flat Pauli-word count.
An approximate tensor can even produce more Pauli words after reconstruction.
Within X-DF, <code>second_factor_threshold</code> separately controls leaf-mode
truncation.

Exercise 4 first isolates the two X-DF truncation controls, then compares
four-leaf X-DF and C-DF against full X-DF as the exact reference.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 4 — approximate H₄ with X-DF and C-DF

In Jupyter, run the exercise cell below. In a terminal, open `chemistry-simulations/double-factorization/` and run

<pre><code>python scripts/04_cudaq_algorithms_compression.py</code></pre>

<p>The script uses <code>explicit_double_factorization</code> and
<code>compressed_double_factorization</code> for a linear
H<sub>4</sub>/STO-3G model, then prints three tables with the same diagnostics:
leaf count, ERI residual, FCI energy shift, and a Jordan--Wigner Pauli-word
count with a documented <code>1e-8</code> coefficient-pruning tolerance.</p>

<p>The first table compares full X-DF with increasingly loose
<code>threshold</code> values. The second fixes <code>threshold=0</code> and
varies <code>max_num_leaves</code>. Read them as two different ways to create
an approximate ERI tensor. The final table compares X-DF and C-DF at the same
four-leaf budget, with full X-DF as the exact reference.</p>

<ol>
  <li>In the threshold table, comment on the number of leaves, the ERI residual, and the Pauli-word count at the stated pruning tolerance.</li>
  <li>Look at the same factors in the second table. For four leaves, does the result change between the threshold and maximum-leaf settings?</li>
  <li>Comment on the trade-off between C-DF and X-DF with four leaves.</li>
</ol>
<p>Answers to these questions are printed in the script’s output.</p>

</td></tr></tbody></table>

[Exercise script](scripts/04_cudaq_algorithms_compression.py)

```python
run_script("scripts/04_cudaq_algorithms_compression.py")
```

C-DF fixes the leaf count and fits orbital rotations and cores to the ERIs.
For fixed rotations, solving for the cores is linear. Optimizing the rotations
is nonlinear and nonconvex: each change affects many integrals, and a local
fit need not be globally best. Exercise 4 allows up to 100 iterations. When the fit reaches that limit, the table reports the result at that budget. A smaller ERI residual also need not give a
smaller energy error or fewer Pauli words. The
[C-DF formulation](https://doi.org/10.1103/PRXQuantum.2.040352) and
[regularized C-DF work](https://doi.org/10.22331/q-2024-06-13-1371) develop
these accuracy–resource trade-offs.

---

## 6. Using the C-DF approximation in LCU

Exercise 5 takes one four-leaf C-DF approximation and encodes it two ways:
expanded into Pauli words, or directly from its orbital frames. Both encode
the same approximate Hamiltonian, so they share its approximation error.

Recall that the useful LCU block is $H/\alpha$, where
$\alpha=\sum_j|c_j|$ sums the absolute branch coefficients. For the same
Hamiltonian and input with nonzero $H|\psi\rangle$, smaller alpha gives a
larger useful component and higher postselection probability, so we want alpha to be smaller.

 Fewer branches
may simplify SELECT, while Givens rotations add circuit work. When comparing
different approximations, check accuracy alongside these resource metrics.
The
[CUDA-Q Algorithms block-encoding guide](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html)
provides the direct DF implementation used below.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 5 — encode C-DF without flattening it

In Jupyter, run the exercise cell below. In a terminal, open `chemistry-simulations/double-factorization/` and run

<pre><code>python scripts/05_direct_df_vs_flat_lcu.py</code></pre>

<p>The script refits four leaves for the same H<sub>4</sub> model using NumPy. Exercise 4 uses CuPy when a GPU is available. The two fits can reach different local solutions, giving different residuals and Pauli-word counts. Exercise 5 encodes <strong>the same fitted Hamiltonian</strong> twice, once as a flat list of Pauli words and once directly from its DF frames. Compare the branch counts and <em>α</em>
values; the shared ERI residual measures the approximation to the original
integrals.</p>

<p>The CUDA-Q Algorithms example uses one orbital frame per leaf and one for
the corrected one-electron term. Its Givens count measures basis changes inside
SELECT. Other double-factorized LCU circuits can rotate a single selected orbital
into place using <em>O</em>(<em>n</em>) rotations for <em>n</em> orbitals.
Selecting the orbital and loading its angles also contribute to the circuit cost. See <a href="https://doi.org/10.1103/PhysRevResearch.3.033055">von Burg et al.</a></p>

<ol>
  <li>Does retaining the DF structure improve the approximation itself? Explain why the ERI residual is shared.</li>
  <li>How do the branch count and <em>α</em> change from flat to direct encoding? For the same input with nonzero <em>H</em>|ψ⟩, which gives a higher postselection probability, and why?</li>
  <li>How many frames and spatial Givens rotations does the direct encoding use? Explain the frame count and why these numbers do not establish which full circuit is cheaper.</li>
</ol>
<p>Answers to these questions are printed in the script’s output.</p>

<details>
<summary>Implementation details and optional circuit check</summary>
<p>The flat encoding uses <code>PauliLCU</code>; the direct encoding uses
NVIDIA's <code>DoubleFactorizedEncoding</code> example in
<code>scripts/support</code>, not an installed package class. Both use the
same one-electron integrals and nuclear-repulsion offset, with coefficient
pruning at <code>1e-8</code> hartree in each representation. Branch counts
include a nonzero combined identity term; <em>α</em> sums absolute retained
coefficients. The Givens count covers spatial rotations entering, connecting,
and leaving frames in SELECT, not native hardware gates.</p>
<p>Add <code>--validate</code> to run both circuits on the Hartree–Fock input
and compare their recovered <em>H</em>|HF⟩ actions with the reconstructed
Hamiltonian (maximum component discrepancy <code>1e-8</code>). This checks
one input, not the whole operator. Circuit execution defaults to NVIDIA
FP64 and can be slow on CPU.</p>
</details>

</td></tr></tbody></table>

[Exercise script](scripts/05_direct_df_vs_flat_lcu.py)

```python
run_script("scripts/05_direct_df_vs_flat_lcu.py")
```

### Reducing alpha while preserving a chosen observable

Exercise 5 changed the representation of one Hamiltonian. Removing a branch
instead changes the Hamiltonian itself. For a distinct Pauli term
$c_jP_j$, removal reduces the flat LCU normalization by $|c_j|$, while
its effect on a fixed state's energy is

$$
|\Delta E_\psi|=|c_j\langle\psi|P_j|\psi\rangle|\leq |c_j|.
$$

The coefficient gives a worst-case bound; the expectation value determines
the actual effect on this state. A larger coefficient can therefore have a
smaller fixed-state energy effect than a smaller coefficient. This does not
mean the term is unimportant for other states or for ground-state energy.
DF leaf removal is more coupled: it changes many ERIs and Pauli coefficients
together. The following small example isolates the state dependence before
the open-ended AI coding project combines accuracy and resource budgets.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 6 — why reducing alpha is not the same as preserving the physics

In Jupyter, run the exercise cell below. In a terminal, open `chemistry-simulations/double-factorization/` and run

<pre><code>python scripts/06_term_removal_sensitivity.py</code></pre>

<p>The script applies <em>R</em><sub>y</sub>(π/2) to <code>q0</code> and
<em>R</em><sub>y</sub>(π/2 − 0.05) to <code>q1</code>, preparing the fixed
two-qubit state</p>

$$
|\psi\rangle =
\bigl(R_y(\pi/2 - 0.05)|0\rangle\bigr)_{q_1}
\otimes \bigl(R_y(\pi/2)|0\rangle\bigr)_{q_0}.
$$

It then uses `cudaq.observe` to evaluate the two-qubit Hamiltonian

$$
\begin{aligned}
H &= 0.1 X_1 + 0.2 X_0 + 0.5 Z_1 \\
  &\quad + 0.8 X_0 Z_1 - 1.0 X_0 X_1 .
\end{aligned}
$$

<p>The script removes one term at a time. It builds <code>PauliLCU</code>
objects before and after removal to compute the reduction in <em>α</em>,
and uses <code>cudaq.observe</code> for the fixed-state energy error.
All three numerical columns use the Hamiltonian's arbitrary energy units.</p>

<ol>
  <li>Why does the alpha reduction equal the removed coefficient's magnitude?</li>
  <li>Compare removing 0.2<em>X</em><sub>0</sub> with removing 0.8<em>X</em><sub>0</sub><em>Z</em><sub>1</sub>. Which saves more alpha, and which disturbs this energy less?</li>
</ol>
<p>Answers to these questions are printed in the script’s output.</p>

</td></tr></tbody></table>

[Exercise script](scripts/06_term_removal_sensitivity.py)

```python
run_script("scripts/06_term_removal_sensitivity.py")
```

---

## 7. Key takeaways

- **What double factorization does.** It re-expresses the four-index ERI
  tensor as a sum of orbital rotations $U^t$ and small symmetric cores
  $Z^t$. It compresses the difficult two-electron representation; it does
  not change the molecule, active space, or number of system qubits.
- **Why it helps.** Each leaf is simple in its own rotated orbital basis, so
  orbital occupations become diagonal after the rotation. This exposes the
  structure used by Givens-rotation networks and double-factorized quantum
  algorithms, and it creates meaningful accuracy--cost choices for the ERIs.
- **The CUDA-Q Algorithms workflow.** Obtain real, spatial-orbital
  chemist-notation ERIs with <code>chemistry.from_pyscf</code>, factor them
  with <code>explicit_double_factorization</code> or
  <code>compressed_double_factorization</code>, then use
  <code>reconstruct_eri</code> and <code>factorization_error</code> to inspect
  an approximation. A reconstructed tensor can be sent to
  <code>chemistry.qubit_hamiltonian</code> and <code>PauliLCU</code>. The CUDA-Q
  Algorithms documentation also provides a user-written worked example,
  <code>DoubleFactorizedEncoding</code>, that implements the public
  <code>BlockEncoding</code> protocol and retains the $U^t,Z^t$ structure.
  It is example code, not a class exported by the installed package.
- **X-DF settings.** X-DF is the transparent baseline: at full numerical rank
  it reconstructs the finite-basis ERIs to numerical precision. Choose the
  first factorization with <code>first_factorization</code> (pivoted Cholesky
  by default or eigendecomposition), and create controlled approximations
  with <code>threshold</code>, <code>max_num_leaves</code>, or
  <code>second_factor_threshold</code>. Use <code>backend="auto"</code>, or
  force <code>"cupy"</code> or <code>"numpy"</code>, for the classical linear
  algebra.
- **C-DF settings.** C-DF fixes <code>num_leaves</code> and optimizes
  its rotations and general cores, so it can achieve a lower ERI residual than
  X-DF at the same leaf budget. Its optimization settings include
  <code>max_iterations</code>, <code>tolerance</code>, and
  <code>inner_solver</code>. This is a nonconvex fit: convergence of a typical
  local run does not prove that the globally best factorization was found.
- **How to judge a result.** Keep ERI residual, a downstream physics
  diagnostic such as an energy shift, and resource proxies such as the
  documented DF Hamiltonian one-norm, <code>PauliLCU.alpha</code>, or a
  Pauli-word count at a stated pruning tolerance separate. The explorer's
  core-entry absolute sum is an illustrative proxy, not either of those
  Hamiltonian norms. Fewer leaves, or a better ERI fit, does not by itself
  guarantee fewer flat Pauli words or a better chemistry result.

<table><tbody><tr><td align="left" bgcolor="#f4edf9" style="background-color: #f4edf9; color: #172016; border-left: 5px solid #8451a6; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟪 </span>Open-ended AI coding project — autoresearch for transferable DF compression

<p><strong>Goal.</strong> Choose one CUDA-Q Algorithms approach—X-DF, plain
C-DF, or RC-DF through positive <code>regularization</code>—and use a coding agent to
search to minimize its resource proxy under a fixed energy-error budget. Then
test whether the resulting settings transfer to other molecules.</p>

<h4>Protocol</h4>
<ol>
<li>Choose three instructor-approved molecules under one geometry, basis,
active-space, orbital, and integral policy; tune on one and hold out two.</li>
<li>Freeze an independent energy diagnostic, reference method, tolerance,
normalization, numerical budget, resource proxy, search space, and tie-break
rule.</li>
<li>Build a CUDA-Q Algorithms harness that validates and scores reconstructed
Hamiltonians and logs all outcomes. Students must write tests for an independent
tiny-system score, Hermiticity, repeatability, invalid inputs, and a deliberate
budget violation.</li>
<li>Split a 20-run-per-molecule tuning cap equally between a grid or random
baseline and AI search; failures count. The agent may propose settings,
compare another library-supported approach, or suggest one literature-derived
variant, but every option must use the same harness and tests. It may not alter
the benchmark, scorer, tests, or log. Freeze the best development setting and
its size-scaling rule, log one held-out transfer run outside the cap, then
unseal and retune each target. Report successful, partial, and failed transfer
without claiming a global optimum.</li>
</ol>

<h4>Deliverables</h4>
<p>Submit the benchmark, harness, student-written tests, run log,
accuracy–resource results, and a concise transfer report with limitations and
an AI audit trail. Plan for six to ten team-hours. Grade reproducibility (35%),
search design (25%), transfer analysis (25%), and AI audit and communication
(15%), not whether the search improves the baseline.</p>

</td></tr></tbody></table>

---

## 8. References

- [CUDA-Q Algorithms preprocessing guide](https://nvidia.github.io/cudaq-algorithms/guide/preprocessing.html) — tensor convention, X-DF/C-DF/RC-DF API, reconstruction, and chemistry bridge.
- [CUDA-Q Algorithms block-encoding guide](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html) — <code>PauliLCU</code>, the <code>BlockEncoding</code> protocol, and the worked direct DF encoding.
- [Cohn, Motta, and Parrish, *Quantum Filter Diagonalization with Compressed Double-Factorized Hamiltonians*](https://doi.org/10.1103/PRXQuantum.2.040352) — compressed double factorization.
- [Oumarou et al., *Accelerating Quantum Computations of Chemistry Through Regularized Compressed Double Factorization*](https://doi.org/10.22331/q-2024-06-13-1371) — RC-DF and the error–one-norm trade-off.
- [Rocca et al., *Reducing the Runtime of Fault-Tolerant Quantum Simulations in Chemistry through Symmetry-Compressed Double Factorization*](https://doi.org/10.1021/acs.jctc.4c00352) — nonconvex optimization, symmetry shifts, and resource trade-offs in SCDF.
