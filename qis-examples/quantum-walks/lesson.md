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

# Quantum Walks: Reading an Encoded Hamiltonian

Measuring the energy of a prepared quantum state can give different results on different runs. The Hamiltonian determines the possible energies, and the prepared state determines how likely each one is. In this lesson, you’ll turn a circuit that encodes the Hamiltonian into a **quantum walk**. Each walk step rotates different energy components by different angles. By repeating the step and measuring the circuit, you can learn about the shape of the energy distribution, including differences that its average and spread alone would miss.

> **Using a coding agent.** For the guided exercises, you can run the supplied scripts yourself or ask a coding agent to help you interpret the code and results. The open-ended AI coding project requires a coding agent. You choose what to test and verify its conclusions.

**What You Will Do:**

- Use an interactive diagram to see why applying the encoding circuit twice returns you to the starting point. Add a sign flip and watch how successive steps build up a rotation.
- Build circuits for one, two, and three walk steps. Check their simulated amplitudes against predictions you can calculate from a small matrix.
- Compare two energy distributions with the same mean and variance. Use the walk measurements to tell which distribution is symmetric and which has a longer tail toward higher energies.

**Prerequisites:**

- Basic Python and familiarity with quantum states, measurement probabilities, and expectation values.
- Familiarity with how extra qubits can encode a scaled Hamiltonian in a larger circuit. For a worked example, see [Block Encoding with a Linear Combination of Unitaries](../lcu-block-encoding/lesson.md).

**Key Terminology:**

- Energy distribution
- Block encoding
- Label register
- Reflection
- Quantum walk
- Qubitization
- Chebyshev polynomial
- Chebyshev moment
- Mean energy
- Variance
- Skewness

**CUDA-Q Syntax:**

- [`PauliLCU`](https://nvidia.github.io/cudaq-algorithms/guide/block_encodings.html) builds the starting encoding from weighted Pauli words.
- [`Walk` and `walk.kernel(power=k)`](https://nvidia.github.io/cudaq-algorithms/guide/qubitization_qsvt.html#the-qubitization-walk) turn the encoding into a walk and build a circuit for $k$ steps.
- [`walk.moments`](https://nvidia.github.io/cudaq-algorithms/guide/qubitization_qsvt.html#chebyshev-moments) computes the moments you’ll use to recover the mean, variance, and skewness of the prepared state’s energy distribution.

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
# folder = 'cuda-q-academic-main/qis-examples/quantum-walks/'
# with ZipFile(archive) as repo:
#     if folder + 'lesson.md' not in repo.namelist():
#         raise FileNotFoundError(f'{folder} is missing from the public main branch.')
#     repo.extractall('/content', [name for name in repo.namelist() if name.startswith(folder)])
```

**After each Colab restart:** Uncomment and run these two lines to select the downloaded lesson folder. Then continue to the shared initialization cell.

```python
# import os
# os.chdir('/content/cuda-q-academic-main/qis-examples/quantum-walks')
```

### All environments — initialize the exercises

Run the cell below once per kernel session, including after a restart. It defines `run_script`, which runs each exercise from its lesson folder.

```python
from pathlib import Path
import subprocess
import sys

lesson_dir = Path('quantum-walks')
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

## 1. Motivation: what can we do with an encoded Hamiltonian?

Having a circuit that contains $H/\alpha$ is a starting point. Depending on the problem, we may want to learn about the Hamiltonian, characterize a prepared state, or change that state in a way determined by the Hamiltonian. Quantum walks provide building blocks for several such tasks:

| What might we want? | Where a quantum walk is used |
|---|---|
| Estimate individual energies, such as a molecule's lowest energy. | **Quantum phase estimation** uses controlled repetitions of a walk to estimate an energy-dependent phase and convert it into an energy. Which energies can be observed depends on the prepared state's overlap with the corresponding energy states. [Electronic-spectrum example](https://arxiv.org/abs/1805.03662). |
| Characterize the energy content of a trial state. | **Energy moments**, averages of powers or polynomials of $H$, describe features such as mean energy and spread. Walk measurements supply polynomial moments; **quantum Lanczos methods** use related data to build a smaller classical energy-estimation problem. [Lanczos example](https://arxiv.org/abs/2208.00567). |
| Retain selected energy components when preparing a state. | **Quantum singular value transformation (QSVT)** combines walks with chosen phases to create a polynomial filter: different energies receive different amplitude factors. |
| Predict how a quantum system evolves. | **Hamiltonian simulation** can combine walks and chosen phases to approximate the physical evolution $e^{-iHt}$, giving another route to the dynamics introduced in [Hamiltonian Simulation with Product Formulas](../hamiltonian-simulation/lesson.md). [Qubitization construction](https://quantum-journal.org/papers/q-2019-07-12-163/). |

The common opportunity is to turn access to the encoded matrix into repeatable, energy-dependent interference. This lesson develops that construction and demonstrates how measurements reveal selected features of the prepared state's energy distribution, including its mean, variance, and skewness.

[LCU block encoding](../lcu-block-encoding/lesson.md) embeds a Hamiltonian inside a larger unitary circuit. We will call that PREPARE–SELECT–UNPREPARE circuit the encoding circuit $U_H$:

$$
(\langle0^a|\otimes I)U_H(|0^a\rangle\otimes I)=A,
\qquad A=H/\alpha.
$$

![PREPARE–SELECT–UNPREPARE is equivalent to one U_H operation on the label and system. The matrix of that same unitary contains H divided by alpha in its zero-label input and output block; the other blocks remain part of every encoding call.](images/nvidia-branded/02-lcu-circuit-and-block.png)

Here $a$ is the number of label qubits, and $I$ is the identity on the system. The **zero-label block** is the part selected by starting and ending the label in $|0^a\rangle$. Its system component is $A|\psi\rangle$, generally unnormalized. The remaining label components are essential to making the full circuit unitary.

We use the [one-qubit LCU example](../lcu-block-encoding/lesson.md#use-cuda-q-algorithms-to-build-lcu-kernels), including its constant energy shift:

$$
H=0.50I+0.75X-0.25Y+1.00Z,
\qquad \alpha=2.50.
$$

Many quantum algorithms make useful information accessible by repeating an operation. In [Hamiltonian Simulation with Product Formulas](../hamiltonian-simulation/lesson.md), Trotterization builds longer evolution by repeating a short evolution step; quantum phase estimation uses controlled powers of a unitary to reveal its eigenphases. Here, we will develop a way to repeat operations built from our encoding so that the output contains polynomials involving powers of $H$.

---

## 2. Steps towards obtaining powers of H

We now have a circuit $U_H$ that encodes $H/\alpha$. We can apply this circuit to a prepared system state $|\psi\rangle$ together with a zero-initialized label register. Its zero-label output contains $(H/\alpha)|\psi\rangle$. How can we reuse this circuit to obtain information involving higher powers of $H$?

For example, the mean energy depends on $\langle\psi|H|\psi\rangle$, while the energy variance also involves $\langle\psi|H^2|\psi\rangle$. Our first step is to understand how repeated circuit operations can produce polynomials of $H/\alpha$ acting on the input. Once we know what those operations produce, we can ask how measurements turn the output into useful properties.

For this Pauli-LCU encoding, applying the complete circuit twice returns the joint state to its starting point. Write $P$ for PREPARE, so UNPREPARE is $P^\dagger$. Each selected signed Pauli word squares to the identity, giving $\mathrm{SELECT}^2=I$. Therefore,

$$
U_H^2
=(P^\dagger\,\mathrm{SELECT}\,P)
 (P^\dagger\,\mathrm{SELECT}\,P)
=P^\dagger\,\mathrm{SELECT}^2P
=I.
$$

This is a property of this construction, not every block encoding. To build higher-order polynomial responses, we will interleave the encoding with another operation.

To make the mechanism easier to follow, **assume for now that the system input is an energy eigenstate $|E\rangle$**. An energy eigenstate satisfies $H|E\rangle=E|E\rangle$. On this input, the encoded operator acts especially simply:

$$
(H/\alpha)|E\rangle=(E/\alpha)|E\rangle.
$$

This lets us follow a single amplitude factor, $E/\alpha$, instead of a general operator acting on a state to understand the core concepts. Afterwards, we will extend the result to any pure input $|\psi\rangle$, which can be expressed as a superposition of energy eigenstates.

With this assumed eigenstate on the system and a zero label, define the joint starting state

$$
|g_E\rangle=|0^a\rangle|E\rangle.
$$

The block-encoding contract fixes its zero-label output to $(E/\alpha)|g_E\rangle$. Write $x=E/\alpha$. Because the full output is normalized, the remaining component has norm $s=\sqrt{1-x^2}$. For $|x|<1$, call the normalized direction of that remainder $|b_E\rangle$. Then

$$
U_H|g_E\rangle=x|g_E\rangle+s|b_E\rangle.
$$

These lowercase $x$ and $s$ are real coefficients. The zero-label component $x|g_E\rangle$ contains the desired encoded action; it is sometimes called the **signal component**. The remainder $s|b_E\rangle$ has only nonzero labels. It is still part of the coherent joint state, not discarded information.

---

## 3. Read the state as a point in a plane

For the eigenstate we are following, $|g_E\rangle$ and $|b_E\rangle$ are two fixed, normalized, orthogonal joint states. The second can contain many nonzero label bit strings; it is still one particular direction. For this encoding, applying $U_H$ keeps the state within their span. This is an **invariant subspace**: no third direction is introduced.

These two directions form an **effective two-level system**, like a qubit within the full register. Constructing a walk that rotates within each such energy subspace is called **qubitization**. We will build that rotation next. At $|E/\alpha|=1$, the remainder vanishes and only one direction is needed.

We can therefore track the state using just its two amplitudes:

$$
c|g_E\rangle+d|b_E\rangle
\quad\longleftrightarrow\quad
\begin{pmatrix}c\\d\end{pmatrix}.
$$

Starting from $(1,0)$, these operations keep the amplitudes real and preserve normalization: $c^2+d^2=1$. We can therefore visualize the state on a unit circle, with horizontal coordinate $c$ for the zero-label amplitude and vertical coordinate $d$ for the remainder amplitude. The arrow represents the full joint state. Its axes are state directions, not spatial positions or individual label bit strings. Starting in $|g_E\rangle$ gives $(c,d)=(1,0)$; one encoding gives $(x,s)$. The chosen energy fixes $x$ and $s$, while applying operations changes $c$ and $d$.

The figure shows how to read these coordinates before and after one encoding call.

![Two panels show the same amplitude plane: the starting joint state g_E at (1,0), and the encoded state at (x,s) after applying U_H. Blue marks the zero-label coordinate c, purple the remainder coordinate d, and green the full joint-state arrow. The hollow marker in panel (b) marks the starting state at (1,0).](images/nvidia-branded/03-encoding-amplitude-plane-v2.png)

*The hollow marker in panel (b) marks the starting state, $(1,0)$.*

We can also show the operator as a small matrix acting on the amplitude column. For this encoding the rule is

$$
\begin{pmatrix}c'\\d'\end{pmatrix}
=
\begin{pmatrix}x&s\\s&-x\end{pmatrix}
\begin{pmatrix}c\\d\end{pmatrix}.
$$

The first matrix column describes the output from $|g_E\rangle$; the second describes the output from $|b_E\rangle$, fixed by the same encoding and its identity $U_H^2=I$. The primes mark the new amplitudes. This is a compact description within our two-state basis, not the full circuit matrix. For now, use it to connect the displayed coordinates to the moving arrow.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 1 — watch the encoding repeat

Open the [Qubitization Walk widget](https://nvidia.github.io/cuda-q-academic/interactive_widgets/qubitization-walk.html).

Pick an eigenstate, choose **Encoding U_H**, and select **Restart**. Click **Apply U_H** several times. Watch the arrow alternate between $(1,0)$ and $(x,s)$, returning to the starting state every second call. Blue shows the zero-label amplitude; purple shows the remainder amplitude. Keep the widget open for the next section.

</td></tr></tbody></table>

---

## 4. Building a walk step

Repeating the encoding alone returns us to the starting state. On the second call, the zero-label part contributes $x^2$ to the return amplitude, while the remainder contributes $1-x^2$: together they give $1$, rather than a higher-power response. We need an operation between encoding calls that changes how these coherent contributions combine.

A simple operation changes the sign of every zero-label amplitude and leaves all nonzero-label amplitudes unchanged. Call it $R$. This **reflection** acts in our plane as

$$
R\begin{pmatrix}c\\d\end{pmatrix}
=
\begin{pmatrix}-1&0\\0&1\end{pmatrix}
\begin{pmatrix}c\\d\end{pmatrix}
=
\begin{pmatrix}-c\\d\end{pmatrix}.
$$

Geometrically, $R$ reflects the arrow across the vertical axis. Applying $U_H$ and then $R$ combines two reflections into a rotation. We call this pair a **walk step**.

In our two-state basis, multiplying the matrices makes the rotation explicit:

$$
W=RU_H
=
\begin{pmatrix}-1&0\\0&1\end{pmatrix}
\begin{pmatrix}x&s\\s&-x\end{pmatrix}
=
\begin{pmatrix}-x&-s\\s&-x\end{pmatrix}.
$$

This has the standard rotation form

$$
\begin{pmatrix}
\cos\theta&-\sin\theta\\
\sin\theta&\cos\theta
\end{pmatrix},
\qquad \cos\theta=-x,\quad\sin\theta=s.
$$

Each completed walk step therefore rotates the state arrow by $\theta$. Two steps apply $W^2=(RU_H)(RU_H)$.

This is the qubitization walk: each energy component evolves within its own two-state subspace, with a rotation angle determined by its energy.

The rightmost operation acts first. Two steps therefore apply $U_H$, $R$, $U_H$, $R$, with no intermediate measurement or reset. This is the [CUDA-Q Algorithms walk convention](https://nvidia.github.io/cudaq-algorithms/conventions.html#qubitization-walk).

![Two walk steps on the joint label and system registers. Each step applies the encoding U_H and then the zero-label reflection R, with no intermediate measurement.](images/nvidia-branded/04-coherent-walk.png)

*Each $U_H$ contains PREPARE–SELECT–UNPREPARE. Each encoding-and-reflection pair is one $W$; the two pairs together implement $W^2$. Each wire represents a register, and the label input $|0\rangle$ abbreviates $|0^a\rangle$. The optional meter measures the label after both steps; repeated runs can estimate the zero-label probability.*

Starting from $(1,0)$, one full step gives $(-x,s)$. After two full steps, the zero-label amplitude is $2x^2-1$, rather than the $1$ obtained from two bare encoding calls. The additional sign flips change the interference so that the higher-power term survives.

$R$ is convenient to implement: apply a conditional phase of $-1$ when all label qubits are zero. This uses the known label pattern, with no knowledge of the energy or eigenstate. An arbitrary rotation in this plane would not by itself tell us how to build its circuit; this sign flip gives a specific operation we can implement and repeat.

The polynomials appearing in these repeated steps have more structure than first meets the eye: they belong to the **Chebyshev polynomial** family, defined by

$$
T_k(\cos\theta)=\cos(k\theta).
$$

The first few are

$$
\begin{aligned}
T_0(x)&=1, & T_1(x)&=x,\\
T_2(x)&=2x^2-1, & T_3(x)&=4x^3-3x.
\end{aligned}
$$

Our walk rotates by an angle $\theta$ with $\cos\theta=-x$, so after $k$ steps its zero-label amplitude is $\cos(k\theta)=T_k(-x)$. Thus the first walk responses are $1$, $-x$, $2x^2-1$, and $-4x^3+3x$: the minus sign in the argument follows CUDA-Q's walk convention.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 2 — alternate the encoding and the sign flip

Return to the widget you opened in Exercise 1, choose **Higher energy** and **Walk U_H → R**, and select **Restart**. One walk step applies two operations: $U_H$, then $R$.

1. Apply **two walk steps**: $U_H$, $R$, $U_H$, $R$. Where do you end up on the unit circle? Record the final coordinates $(c,d)$.
2. What polynomial in $x$ describes the blue return amplitude after those two walk steps? Which Chebyshev polynomial is it? Compare its highest power of $x$ with the one-step response, $-x$.
3. From a restart, apply **three walk steps** for each eigenstate. What changes between the higher- and lower-energy selections: $E$, $x=E/\alpha$, the polynomial expression, or the final amplitude $c$? Compare the signed amplitude with the zero-label probability shown below it.

<details class="exercise-answer">
<summary>Show Exercise 2 answers and observations</summary>
<p>Begin with <strong>Higher energy</strong> and <strong>Walk U_H → R</strong>. The starting coordinates are (c, d) = (1, 0), with fixed coefficients x ≈ 0.709902 and s ≈ 0.704301. Each click applies one operation; two clicks complete one walk step.</p>
<p><strong>1. Where do two walk steps end on the unit circle?</strong> For the higher-energy selection, the final coordinates are approximately (0.007922, −0.999969). Four clicks take you through the following coordinates:</p>
<table>
<thead><tr><th>After applying</th><th>Coordinates (c, d)</th><th>Higher-energy example</th></tr></thead>
<tbody>
<tr><td>First U<sub>H</sub></td><td>(x, s)</td><td>(0.709902, 0.704301)</td></tr>
<tr><td>First R</td><td>(−x, s)</td><td>(−0.709902, 0.704301)</td></tr>
<tr><td>Second U<sub>H</sub></td><td>(s<sup>2</sup> − x<sup>2</sup>, −2xs)</td><td>(−0.007922, −0.999969)</td></tr>
<tr><td>Second R</td><td>(x<sup>2</sup> − s<sup>2</sup>, −2xs)</td><td>(0.007922, −0.999969)</td></tr>
</tbody>
</table>
<p>You end near the bottom of the circle, slightly to the right of the vertical axis. The vertical coordinate is close to −1 but is not exactly −1. R flips the horizontal coordinate and leaves the vertical coordinate unchanged. The gold arc summarizes the net rotation of a completed walk step.</p>
<p><strong>2. What polynomial describes the blue amplitude?</strong> The amplitude is c = x<sup>2</sup> − s<sup>2</sup> = 2x<sup>2</sup> − 1 = T<sub>2</sub>(−x). This also equals T<sub>2</sub>(x), because T<sub>2</sub> is even. Its highest power is x<sup>2</sup> (degree 2), compared with x<sup>1</sup> (degree 1) in the one-step response −x. Higher degree does not necessarily mean a larger amplitude: the value still depends on the selected energy through x = E/α.</p>
<p><strong>Keep the two sets of symbols separate.</strong> x and s are fixed coefficients of the encoding for the selected energy. c and d are the current state coordinates. The equation c<sup>2</sup> + d<sup>2</sup> = 1 expresses normalization at every point. After two bare encoding applications, c = x<sup>2</sup> + s<sup>2</sup> = 1 and d = 0. That computes one coordinate for that particular output; it does not replace the normalization equation. After two walk steps, c = x<sup>2</sup> − s<sup>2</sup> and d = −2xs, and their squared values still sum to 1.</p>
<p><strong>3. What changes between the two eigenstates?</strong> Three walk steps require six clicks from a restart. Both selections produce the same polynomial: c = T<sub>3</sub>(−x) = −4x<sup>3</sup> + 3x.</p>
<table>
<thead><tr><th>Eigenstate followed</th><th>Energy E</th><th>x = E/α</th><th>Amplitude c</th><th>Probability c<sup>2</sup></th></tr></thead>
<tbody>
<tr><td>Higher energy</td><td>1.774755</td><td>0.709902</td><td>0.698655</td><td>0.488119</td></tr>
<tr><td>Lower energy</td><td>−0.774755</td><td>−0.309902</td><td>−0.810655</td><td>0.657161</td></tr>
</tbody>
</table>
<p>Selecting a different eigenstate changes which fixed energy E and value x we follow, so the same polynomial evaluates to a different amplitude. The selected energy E labels the same two-dimensional plane throughout the walk; the changing quantities are c and d. The widget is not measuring a new energy. Changing the selection restarts the widget. The polynomial value is a <strong>signed amplitude</strong>; squaring it gives the zero-label probability. The encoding already determines the energy-dependent response without needing E as an input to the circuit.</p>
</details>

</td></tr></tbody></table>

---

## 5. What if our input is not an eigenstate?

The eigenstate assumption only simplified the explanation. By linearity, the same walk applies its polynomial to any prepared pure input $|\psi\rangle$:

$$
W^k(|0^a\rangle|\psi\rangle)
=|0^a\rangle T_k(-H/\alpha)|\psi\rangle
+|\mathrm{remainder}_k\rangle.
$$

The remainder has nonzero labels. The zero-label part is generally unnormalized: after two steps it contains $(2H^2/\alpha^2-I)|\psi\rangle$, not simply $H^2|\psi\rangle$. No eigenstate preparation is required. We have produced a polynomial state component; extracting measured properties comes later.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 3 — compare NumPy polynomials with a CUDA-Q walk

In Jupyter, run the exercise cell below. In a terminal, open `qis-examples/quantum-walks/` and run

<pre><code>python scripts/01_walk_blocks.py</code></pre>

The script constructs the Hamiltonian from NumPy Pauli matrices, then sets `A = H / encoding.alpha`. The two-step prediction is `2 * (A @ A) - I`, where `@` multiplies matrices. The same script checks one, two, and three steps.

Independently, `PauliLCU` builds the quantum encoding. `Walk.kernel(power=k, uncompute=True, state_prep=...)` constructs a circuit for the chosen input and number of steps. CUDA-Q implements the same walk using one initial PREPARE, repeated SELECT operations and reflections about the prepared label state, and one final UNPREPARE. With `uncompute=True`, this complete circuit implements the $W^k$ described above. The final UNPREPARE returns to the label basis used in our figures; it does not measure or reset the label. `cudaq.get_state` runs that circuit, and `sim_utils.good_subspace` extracts its zero-label system amplitudes. The outputs for $|0\rangle$ and $|1\rangle$ form the two columns of the selected matrix. In the API terminology, **ancilla** refers to our label register, and **good subspace** refers to its all-zero sector.

1. **Check the polynomial.** Compare the printed NumPy and CUDA-Q matrices for two steps. Do all complex entries match? How does this differ from the printed $A^2$ matrix?
2. **Check the convention.** One and three steps produce $T_k(-A)$, with the odd-order minus sign. Why would testing only two steps fail to detect the opposite sign convention? Would comparing only probabilities detect that overall sign?

API reference: [PauliLCU](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.pauli_lcu.PauliLCU), [Walk.kernel](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.qubitization.Walk.kernel), and [walk sign conventions](https://nvidia.github.io/cudaq-algorithms/conventions.html#qubitization-walk).

Full complex amplitudes are simulator diagnostics, not direct hardware measurements. Keep the extracted columns unnormalized for this comparison.

</td></tr></tbody></table>

[Exercise script](scripts/01_walk_blocks.py)

```python
run_script("scripts/01_walk_blocks.py")
```

---

## 6. How can a walk help us learn properties of a Hamiltonian?

Knowing a Hamiltonian’s lowest energy is only one possible goal. We may want to know which excitations a system supports, which ones a probe can access strongly, or how much response lies within a particular energy range. These questions concern the structure and weights of its spectrum. Quantum walks give us polynomial averages that can be combined to extract this information. We will begin by seeing how a few such averages distinguish different energy distributions.

The distribution depends on **both the Hamiltonian and the prepared state**. Write

$$
|\psi\rangle=\sum_j c_j|E_j\rangle,
\qquad w_j=|c_j|^2.
$$

The Hamiltonian determines the energies $E_j$ and their eigenstates; the input determines the **spectral weights** $w_j$. These are the probabilities associated with each eigenstate component.

It turns out we can access properties of the spectrum by using **Chebyshev moments**: polynomial averages of the encoded Hamiltonian in our input state.

$$
\mu_k=\langle\psi|T_k(H/\alpha)|\psi\rangle
=\sum_j w_jT_k(E_j/\alpha).
$$

How do we measure these averages? Measuring the label register gives a probability, rather than the signed polynomial amplitude. But that probability gives us a useful route to **even-order moments**.

For one eigenstate, after $p$ completed walk steps the zero-label amplitude is $\cos(p\theta)$. Its probability is therefore

$$
P_0(p)=\cos^2(p\theta)
=\frac{1+\cos(2p\theta)}{2}
=\frac{1+T_{2p}(E/\alpha)}{2}.
$$

The last equality uses $\cos\theta=-E/\alpha$ and the Chebyshev identity $T_k(-x)=(-1)^kT_k(x)$: even orders have the same value at $x$ and $-x$. For a superposition, summing over the orthogonal energy components with weights $w_j$ gives

$$
\boxed{\mu_{2p}=2P_0(p)-1.}
$$

For example, **one completed walk step measures the second moment**: assign $+1$ when the label is all zero and $-1$ otherwise, then average over repeated runs.

Odd-order moments use a different measurement. CUDA-Q measures the signed SELECT operator as an observable, using a circuit with the final UNPREPARE omitted. [`Walk.moments`](https://nvidia.github.io/cudaq-algorithms/api/python_api.html#cudaq_algorithms.qubitization.Walk.moments) constructs the appropriate even- and odd-order circuits and uses `cudaq.observe` to obtain $\langle T_k(H/\alpha)\rangle$; no manual sign correction is needed. See the [CUDA-Q Algorithms guide to Chebyshev moments](https://nvidia.github.io/cudaq-algorithms/guide/qubitization_qsvt.html#chebyshev-moments) for details of the measurement circuits and observables.

To convert these numbers into energy statistics, replace $x$ with $H/\alpha$ in each polynomial identity, take its expectation value in the input state, and rearrange to isolate the desired average of a power of $H$:

$$
\begin{aligned}
T_1(x)=x
&\quad\Longrightarrow\quad \langle H\rangle=\alpha\mu_1,\\
T_2(x)=2x^2-1
&\quad\Longrightarrow\quad \langle H^2\rangle=\alpha^2\frac{1+\mu_2}{2},\\
T_3(x)=4x^3-3x
&\quad\Longrightarrow\quad \langle H^3\rangle=\alpha^3\frac{\mu_3+3\mu_1}{4}.
\end{aligned}
$$

All averages below refer to the prepared input state. In particular, $\langle H^r\rangle$ means the average of the energy outcomes raised to power $r$, not the average energy raised to that power.

| Property | Calculation from averages of powers of $H$ | What it describes |
|---|---|---|
| **Mean energy** $m$ | $m=\langle H\rangle$ | The average energy outcome. |
| **Energy variance** $\sigma^2$ | $\sigma^2=\langle H^2\rangle-\langle H\rangle^2$ | The spread of energy outcomes around the mean. |
| **Skewness** $\gamma_1$ | $\gamma_1=\dfrac{\langle H^3\rangle-3m\langle H^2\rangle+2m^3}{\sigma^3}$ | Asymmetry, measured by the average cubed deviation from the mean, divided by $\sigma^3$. |

Here $m$ comes from the first row and $\sigma=\sqrt{\sigma^2}$ is the **standard deviation**, obtained from the second row. The skewness formula requires $\sigma>0$.

Cubing the deviations preserves their signs and emphasizes distant energies. Positive skewness means the positive deviations dominate this cubic average; negative skewness means the negative deviations dominate. A distribution symmetric about its mean has zero skewness, although zero skewness alone does not prove symmetry. It is dimensionless, unlike variance, which has squared energy units. This is the [standardized third central moment](https://www.itl.nist.gov/div898/handbook/eda/section3/eda35b.htm); **$\mu_3$ itself is not the skewness**.

The energy spread describes the input state, not measurement error from taking finitely many circuit runs.

<table><tbody><tr><td align="left" bgcolor="#edf7e5" style="background-color: #edf7e5; color: #172016; border-left: 5px solid #589326; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟩 </span>Exercise 4 — can moments distinguish these distributions?

Compare the two three-qubit Hamiltonians supplied in [the exercise script](scripts/02_walk_moments.py). Both use the same input $|+++\rangle=|+\rangle^{\otimes3}$, prepared with one Hadamard per qubit. Both Hamiltonians contain only products of Pauli $Z$, so the eight computational-basis states are energy eigenstates. The input $|+++\rangle$ gives each probability $1/8$.

![Energy distributions for the same plus-plus-plus input. Hamiltonian A has energies −2.7, −0.9, −0.5, −0.1, 0.1, 0.5, 0.9, 2.7. Hamiltonian B has energies −1.5, −1.1, −0.9, −0.7, −0.5, −0.1, 2.1, 2.7. Each listed energy has probability one eighth. A is symmetric about zero; B has six negative energies and two more distant positive energies.](images/nvidia-branded/05-energy-distributions.png)

*These are exact classical reference distributions. Stem positions are energies; heights are probabilities. Both panels use the same axes.*

Predict the skewness signs. In Jupyter, run the exercise cell below. In a terminal, open `qis-examples/quantum-walks/` and run `python scripts/02_walk_moments.py`. The script measures moments 0–3, converts them to mean, variance, and skewness, and compares them with the figure's values. It uses exact simulator expectations.

1. **Read the shapes, then check.** Predict the sign of each distribution's skewness from the figure. Do the measured mean, variance, and skewness agree with the reference values?
2. **Identify the new information.** Compare $\mu_1$ and $\mu_2$ between A and B, then compare $\mu_3$. What difference between these distributions would we miss if we stopped at the first two moments?
3. **Separate Hamiltonian from input.** Without running another circuit, predict what would happen to the figure if we prepared $|000\rangle$ instead. It has energy $2.7$ for both Hamiltonians. Which energy weights, mean, and variance would change? Would skewness still be defined?

</td></tr></tbody></table>

[Exercise script](scripts/02_walk_moments.py)

```python
run_script("scripts/02_walk_moments.py")
```

---

## 7. Key takeaways

- **Turn an encoding into a walk.** `PauliLCU` encodes $H/\alpha$, and `Walk(encoding)` supplies circuits that combine it with a label reflection. For this construction, each energy component undergoes an effective two-state rotation: qubitization.
- **Apply polynomials to a prepared state.** `Walk.kernel(power=k, uncompute=True, state_prep=...)` produces the zero-label component $T_k(-H/\alpha)|\psi\rangle$. This works for a general input, without knowing its eigenstates; the selected component is generally unnormalized.
- **Extract energy statistics through measurements.** `Walk.moments` returns $\langle T_k(H/\alpha)\rangle$ with the sign convention handled internally. Classical combinations of these numbers give mean energy, variance, and skewness, as Exercise 4 demonstrates.
- **Interpret and verify what you learn.** Moments describe the Hamiltonian together with the input state's energy weights. A few moments reveal selected features, not a unique full spectrum. Independent small-system calculations let us check that the CUDA-Q results have the intended meaning.

This leads to **quantum singular value transformation (QSVT)** and the choice of polynomial applied to an encoded Hamiltonian.

<table><tbody><tr><td align="left" bgcolor="#f4edf9" style="background-color: #f4edf9; color: #172016; border-left: 5px solid #8451a6; padding: 1em;">

### <span aria-hidden="true" style="display:none">🟪 </span>Open-ended AI coding project — estimate a ground energy from quantum-walk moments

<p><strong>Challenge.</strong> Study Kirby, Motta, and Mezzacapo’s <a href="https://arxiv.org/abs/2208.00567"><em>Exact and efficient Lanczos method on a quantum computer</em></a>. Use CUDA-Q to reproduce a clearly identified energy-estimation result or convergence trend from the paper: obtain Chebyshev moments with quantum walks, then use them in a small classical eigenvalue calculation.</p>

<ul>
<li><strong>Study and scope.</strong> Explain how the method turns moments into an energy estimate. Choose a tractable result to reproduce and identify its Hamiltonian, input state, and numerical settings. If you reduce the system size, distinguish the adapted calculation from the published result.</li>
<li><strong>Plan verification before implementation.</strong> State what agreement with the paper would look like, which quantities you will compare, and your tolerances and failure conditions. Include independent small-system checks of the moments and energy estimates. Match or explicitly account for differences in normalization, input preparation, and measurement noise.</li>
<li><strong>Reproduce, then explore.</strong> Run the comparison and explain any discrepancies. After verifying the baseline, try another system of your choosing or investigate how input overlap or the number of moments affects accuracy. Keep the extension separate from the reproduction.</li>
<li><strong>Use AI critically.</strong> Use a coding agent to help implement or test your moment-based energy estimate. Verify its claims and retain a short log of material prompts, tools, proposed changes, and the checks used to accept or reject them.</li>
</ul>

<p><strong>Deliverables.</strong> Submit your verification plan, reproducible code and run settings, a comparison plot or table, and a short account of the results, limitations, and AI contributions. A well-supported discrepancy or lack of improvement is a valid finding.</p>

</td></tr></tbody></table>

---

## 8. Grounding references

- [CUDA-Q Algorithms: qubitization and QSVT](https://nvidia.github.io/cudaq-algorithms/guide/qubitization_qsvt.html) — walk kernels, measured moments, and preparation injection.
- [CUDA-Q Algorithms: conventions](https://nvidia.github.io/cudaq-algorithms/conventions.html) — raw walk sign and reflection gate versus observable.
- [CUDA-Q Algorithms: Python API](https://nvidia.github.io/cudaq-algorithms/api/python_api.html) — `PauliLCU`, `Walk`, and simulator diagnostics.
- [Low and Chuang, Hamiltonian Simulation by Qubitization](https://quantum-journal.org/papers/q-2019-07-12-163/) — invariant rotations and the qubitization construction.
- [Babbush et al., Encoding Electronic Spectra in Quantum Circuits with Linear T Complexity](https://arxiv.org/abs/1805.03662) — walk-based phase estimation for electronic energies.
