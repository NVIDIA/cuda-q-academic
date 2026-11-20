# Lesson 2 — Hamiltonian Evolution with Product Formulas

This lesson follows a prepared state through time. Using small spin models
and CUDA-Q, we connect Hamiltonian evolution to measurable predictions and
build approximate evolution circuits with product formulas.

**Prerequisites:** Know basic quantum gates, measurement, state vectors, and
matrix multiplication, and be able to run a Python script.
[Lesson 1](../../chemistry-simulations/state-preparation/lesson.md) supplies the state-preparation context;
Pauli words and evolution conventions are introduced below.

**What You Will Do:** By the end, you should be able to:

- Connect Hamiltonian evolution to changes in measurable quantities.
- Explain how product formulas turn a Hamiltonian into an evolution circuit.
- Compare simulation accuracy with circuit cost.

**Key Terminology:** Trotterization, product formulas, Hamiltonian evolution.

**CUDA-Q Syntax:** `cudaq.evolve` · `trotter.Trotter`.

**Solutions:** The [exercise scripts](exercise/) contain the worked examples.

**GPU Required:** The dynamics exercises use the CUDA-Q Dynamics target.

Run the Python exercises in a CUDA-Q 0.15 environment with CUDA-Q Algorithms 0.1.0.

## Motivation

A prepared state gives an initial condition. The **Hamiltonian** $H$ describes
the energies and interactions that govern what happens next. Simulating this
evolution helps us predict physical behavior, from excitation transfer and
magnetic response to molecular dynamics.

![Hamiltonian simulation schematic: a Hamiltonian sets the evolution, a smooth green curve represents exact evolution, and a dashed blue path represents a product-formula approximation. Applications include chemical reactions, magnetism, energy levels, and response in time.](images/trotter_figure.png)


Direct classical simulation provides a reference for small systems, but
storing a general quantum state becomes exponentially expensive. This lesson
explores how product formulas implement evolution on qubits and how to balance
accuracy against circuit cost. We use time-independent Hamiltonians and begin
with a small classical calculation to make the prediction concrete.

## What Hamiltonian evolution tells us

Hamiltonian evolution answers a concrete question: given a prepared initial
state $|\psi(0)\rangle$, what will the system be like at a later time, and
what measurement outcomes should we expect? The Hamiltonian encodes the
energies and interactions in the model that govern this change.

The final state itself is not usually the reported result. We instead choose an observable
$O$ to measure with that final state.

$$
\langle O\rangle_t=\langle\psi(t)|O|\psi(t)\rangle.
$$

This observable trajectory turns the evolving quantum state into a physical
prediction.

For a closed system, the Schrödinger equation is

$$
i\frac{d}{dt}|\psi(t)\rangle=H|\psi(t)\rangle,
$$

where we use units with $\hbar=1$. With a time-independent Hamiltonian,

$$
|\psi(t)\rangle=U(t)|\psi(0)\rangle,
\qquad U(t)=e^{-iHt}.
$$

### An Example Evolution of a Simple Hamiltonian

For a system encoded in qubits, we describe its Hamiltonian using simple
single-qubit building blocks: the **Pauli operators** $X$, $Y$, and $Z$,
together with the identity $I$. Their actions on the computational basis are

$$
\begin{aligned}
X|0\rangle &= |1\rangle, & X|1\rangle &= |0\rangle, \\
Y|0\rangle &= i|1\rangle, & Y|1\rangle &= -i|0\rangle, \\
Z|0\rangle &= |0\rangle, & Z|1\rangle &= -|1\rangle.
\end{aligned}
$$

Thus $X$ flips the basis state, $Z$ changes the sign of $|1\rangle$, and
$Y$ combines a flip with a phase factor. The identity leaves either state
unchanged.

For several qubits, a **Pauli word** (also called a **Pauli string**) assigns
one of $I$, $X$, $Y$, or $Z$ to each qubit. Mathematically, it is a tensor
product of these single-qubit operators. For example, $X_0X_1$ applies $X$
to both qubits, while $Z_0$ applies $Z$ to qubit 0 and implicitly applies
$I$ to the other qubits.

Any qubit Hamiltonian can be expressed as a weighted sum of Pauli words:

$$
H=\sum_j h_j P_j,
$$

where $P_j$ is a Pauli word and the real coefficient $h_j$ sets the strength
and sign of that term. This representation lets us describe individual
qubit energies and interactions in a common language. Product formulas will
use these terms to build the evolution circuit.

**Qubit-order convention.** Throughout these lessons, occupation kets use
$|q_{n-1}\cdots q_1q_0\rangle$: qubit 0 is on the right and contributes
$2^0$ to the CUDA-Q statevector index. Thus $X$ on qubit 0 prepares
$|01\rangle_{q_1q_0}$, whose amplitude is at index 1.

CUDA-Q **Pauli strings** instead place qubit 0 on the left: `"XXZ"`
means $X_0X_1Z_2$. In our ket basis, its dense matrix is
$Z\otimes X\otimes X$. CUDA-Q **sample bitstrings** also put qubit 0
first, so the same two-qubit state above is reported as `"10"` by
`cudaq.sample`. The exercises' printed kets and `PREPARED_INPUT` labels
use the lesson's descending order; they are not raw sample bitstrings.

Consider a two-qubit model with a detuning parameter $\Delta$ and an
exchange coupling $g$:

$$
H=\frac{\Delta}{2}(Z_0-Z_1)
 +\frac{g}{2}(X_0X_1+Y_0Y_1).
$$

- **Detuning $\Delta$ (`DETUNING`)** sets the energy imbalance between the
  two sites through the $Z_0-Z_1$ term. At $\Delta=0$, this imbalance vanishes.
- **Coupling $g$ (`COUPLING`)** sets the strength of the $XX+YY$ interaction,
  which transfers an excitation between the sites. At $g=0$, no transfer occurs.

The script defaults are $\Delta=0.8$ and $g=1.2$. Each is divided by two
in the Hamiltonian, giving the model used in the plot and later exercises:

$$
H=0.4(Z_0-Z_1)+0.6(X_0X_1+Y_0Y_1).
$$



The plot below shows the shared model starting from $|01\rangle_{q_1q_0}$.
CUDA-Q Dynamics evolves the state and computes the expectation value of Pauli
$Z$ on $q_1$ at each time. The script converts that value to the plotted
excited-state population:

$$
P(q_1=1)=\frac{1-\langle Z_1\rangle}{2}.
$$

In other words, the curve gives the probability that a measurement finds the
excitation on $q_1$.

![CUDA-Q Dynamics simulation of excitation transfer in a detuned two-site XY exchange model. The system starts in |01>, with an excitation on q0, and the curve plots the probability P(q1 = 1) that it is found on q1.](images/dynamics_trajectory.svg)

*Figure — CUDA-Q Dynamics directly simulates the fixed two-site XY exchange
Hamiltonian from $|01\rangle_{q_1q_0}$, which places one excitation on
$q_0$. The curve is $P(q_1=1)$: the probability that a measurement finds
the excitation on $q_1$. Its rise and return show coherent excitation
transfer between the coupled sites.*

Many useful models instead have a time-dependent Hamiltonian $H(t)$, such as
when an applied pulse, drive, or changing field changes the system. Their
evolution generally requires time ordering rather than the simple exponential
$e^{-iHt}$. Here we deliberately hold $H$ fixed after preparation.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 1 — simulate the shared model classically</h3>
<p>Answers to these questions are printed in the script’s output.</p>

<p>From <code>exercise/</code>, run <code>python 01_dynamics_observables.py</code> with the defaults first. Then change one marked control at a time and compare with that baseline:</p>

<ol>
<li>Set <code>COUPLING = 0.60</code> ($g=0.60$). How do the excitation-transfer rate and peak population change? Restore <code>COUPLING = 1.2</code>.</li>
<li>Set <code>DETUNING = 0.00</code> ($\Delta=0$). Does removing the energy imbalance make transfer more complete? Restore <code>DETUNING = 0.8</code>.</li>
<li>Set <code>PREPARED_INPUT = "10"</code>, placing the initial excitation on $q_1$. Does the new <code>P(q1 = 1)</code> trace equal one minus the original trace?</li>
</ol>

<p>Restore all defaults, including <code>PREPARED_INPUT = "01"</code>, before the later Trotter comparison.</p>

</div>

[Exercise script](exercise/01_dynamics_observables.py)

This closed-system exercise uses CUDA-Q Dynamics as a direct classical
numerical simulation: it stores and evolves the statevector rather than
running a quantum circuit.
CUDA-Q Dynamics can distribute compatible calculations across multiple GPUs
and nodes, pooling their memory to simulate larger systems. That extends the
reach of brute-force simulation, but does not change its exponential scaling:
a general closed $n$-qubit state needs $2^n$ complex amplitudes to store.

To carry a general evolution problem beyond the reach of direct statevector
simulation on classical hardware, we need an efficient quantum circuit that
implements Hamiltonian evolution.

## From a model to an evolution circuit

Hamiltonian evolution is a three-part circuit task:

1. **Prepare an input.** Assume a circuit has prepared the desired initial
   state $|\psi(0)\rangle$. This separation is useful, but preparation may
   itself be difficult; see [Lesson 1 — State Preparation](../../chemistry-simulations/state-preparation/lesson.md).
2. **Implement the evolution.** Build a circuit that acts like the desired
   time-evolution operator.
3. **Read out the question of interest.** Append the appropriate measurement
   operations and estimate the chosen observable from repeated shots.

The second step is the central challenge. Strictly speaking, we do not “apply
the Hamiltonian” itself. The Hamiltonian *generates* the unitary evolution

$$
U(t)=e^{-iHt}.
$$

A quantum processor has a finite set of elementary gates; it does not have one
gate that accepts an arbitrary $H$ and performs the full matrix exponential.
The naïve exact approach would form the full $2^n\!\times\!2^n$ matrix for
$H$, calculate $e^{-iHt}$, then compile that generic unitary. At the
system sizes where we need a QPU, both the full matrix and a generic exact
decomposition are exponentially large. This route therefore defeats the
purpose of quantum simulation.

Instead, after mapping a model to qubits, we use the Hamiltonian's structure.
It is typically a sum of short Pauli terms,

$$
H=H_1+H_2+\cdots+H_m,
$$

and each individual evolution $e^{-iH_jt}$ can have a compact circuit. The
question is whether these small circuits can be combined to reproduce the
evolution of the full sum.

### What does the matrix exponential mean?

**Learning goal.** For one Pauli word, understand $e^{-iHt}$ as a matrix that
acts on a statevector, then verify that a short quantum circuit produces the
same evolved state.

The exponential in $U(t)=e^{-iHt}$ is a **matrix exponential**, not an
entry-by-entry exponential. It is defined by the same power series as the
ordinary exponential, with matrix multiplication in each power:

$$
e^{-iHt}=I+(-iHt)+\frac{(-iHt)^2}{2!}
       +\frac{(-iHt)^3}{3!}+\cdots.
$$

For a general many-qubit $H$, evaluating those matrix powers is not how we
will build a useful circuit. But this definition reveals why a single Pauli
word is unusually simple. Let

$$
H=\alpha P,
$$

where $P$ is any Pauli word, such as $X_0X_1$ or $Z_0$. Every Pauli word
squares to the identity, $P^2=I$. Its even powers are therefore $I$ and its
odd powers are $P$. Grouping the even and odd terms in the series gives

$$
\begin{aligned}
e^{-i\alpha Pt}
&=\left(1-\frac{(\alpha t)^2}{2!}+\frac{(\alpha t)^4}{4!}-\cdots\right)I\\
&\quad-i\left(\alpha t-\frac{(\alpha t)^3}{3!}
              +\frac{(\alpha t)^5}{5!}-\cdots\right)P\\
&=\cos(\alpha t)I-i\sin(\alpha t)P.
\end{aligned}
$$

For the one-qubit example $P=X$, this is exactly a standard rotation:

$$
e^{-i\alpha Xt}=R_x(2\alpha t),
\qquad
R_x(\theta)=e^{-i\theta X/2}.
$$

This equality is the bridge from the model to a circuit: an $X$-word with
coefficient $\alpha$ is implemented by an $R_x$ gate whose angle is
$2\alpha t$. A $Z$-word similarly becomes $R_z(2\alpha t)$. These are exact
identities for one word; no approximation has entered yet.

The same idea extends to a multi-qubit *single* word. Consider the three-qubit
Hamiltonian used in Exercise 2,

$$
H=\alpha X_0X_1Z_2.
$$

CUDA-Q packages that gate pattern as the `exp_pauli` operation. It implements
$e^{i\theta P}$ for a supplied Pauli word $P$, so the target evolution in this
example is expressed directly as
`exp_pauli(-alpha * t, qubits, cudaq.pauli_word("XXZ"))`. The negative angle
supplies the minus sign in $e^{-i\alpha Pt}$.

CUDA-Q expands this one-word operation into elementary basis changes, parity
computation, a phase rotation, and uncomputation. The circuit in the figure is
that exact `exp_pauli` expansion. The Exercise 2 input-preparation $X$ gate is
deliberately not included because it is not part of the evolution operation.

![Matrix exponential versus CUDA-Q circuit: a finite Taylor approximation to the target unitary on the left and the exact exp_pauli circuit for the same X0 X1 Z2 Pauli word on the right.](images/matrix-exponential-vs-cudaq-circuit.png)

*Figure — Two routes to the target one-word evolution,
$e^{-i\alpha X_0X_1Z_2t}$. The left side constructs an $8\times8$ matrix
approximation with a finite Taylor sum. The right side uses a short circuit:
it is the exact gate-level expansion of CUDA-Q's `exp_pauli` call, without
the separate input-preparation gate. The finite Taylor sum used in the
exercise is a numerical approximation to the left-side matrix; the circuit is
exact for this one Pauli word.*

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 2 — build a one-word evolution</h3>
<p>Answers to these questions are printed in the script’s output.</p>

<p>From <code>exercise/</code>, run <code>python 02_matrix_exponential.py</code>.
It holds the three-qubit
Hamiltonian <code>H = ALPHA * X0 X1 Z2</code>, the input <code>|001&gt;</code>,
and the total time fixed. It then makes two calculations:</p>

<ol>
<li><strong>NumPy Taylor series.</strong> Build the full 8 by 8 matrix and
evaluate <code>U_Taylor = I + M + M²/2! + ...</code>, with
<code>M = -i H t</code>. Apply that finite Taylor approximation to the input
statevector. At a finite truncation, it need not preserve the state's norm.</li>
<li><strong>CUDA-Q circuit.</strong> Call
<code>exp_pauli(-ALPHA * TOTAL_TIME, qubits, cudaq.pauli_word("XXZ"))</code>.
CUDA-Q compiles the exact basis-change, parity, rotation, and uncomputation
gates for the same one Pauli word.</li>
</ol>

<p>The script prints both output statevectors, the Taylor state's norm, the
fidelity after normalizing the Taylor state, and their phase-aligned difference.
That difference removes an unobservable global phase before comparing the two
normalized states. First change <code>TAYLOR_TERMS</code> to a small value, then
increase it until the norm approaches one and the two methods agree closely.</p>

</div>

[Exercise script](exercise/02_matrix_exponential.py)

### What changes when the Hamiltonian has more than one Pauli word?

So far, we have deliberately used the easy case $H=\alpha P$: one Pauli word
with one exact evolution circuit. Realistic Hamiltonians almost always contain
many Pauli words,

$$
H=\alpha_1P_1+\alpha_2P_2+\cdots+\alpha_mP_m.
$$

Each word still has its own compact, exact circuit. The new question is whether
we can simply place those circuits one after another and obtain the evolution
of the full sum. The answer depends on how the terms relate to one another.

For two terms, $H=A+B$, commutation gives an exact separation:

$$
[A,B]=0
\qquad\Longrightarrow\qquad
e^{-i(A+B)t}=e^{-iAt}e^{-iBt}.
$$

In that special case, we can apply the compact circuit for $A$ and then the
compact circuit for $B$ and obtain the correct full evolution. For
noncommuting terms, the same one-pass sequence is generally different from
$e^{-i(A+B)t}$. The discrepancy is an evolution error, not merely a different
circuit arrangement. We therefore need a systematic approximation method that
controls this error while keeping the circuit practical.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 3 — test when a term split is exact</h3>
<p>Answers to these questions are printed in the script’s output.</p>

<p>From <code>exercise/</code>, run <code>python 03_commutation_check.py</code>.
It prepares <code>|000⟩</code>
and uses one final time for two three-qubit cases. Both share
<code>A = α Z₀</code>. The second term is <code>B = β X₀ X₁</code> in the
noncommuting case and <code>B = β X₁ X₂</code> in the commuting case.</p>

<p>For each case, the CUDA-Q circuit applies the two exact one-word operations
once: <code>exp(-i B t) exp(-i A t)</code>, so <code>A</code> acts first. A
separate CUDA-Q Dynamics calculation evolves the complete
<code>H = A + B</code> to that same final time. Treat its final state as the
full-Hamiltonian reference.</p>

<p>Compare the final-state fidelities for the commuting and noncommuting cases.</p>

</div>

[Exercise script](exercise/03_commutation_check.py)


## Trotterization: product formulas for a Pauli sum

Exercise 3 showed the obstacle: for noncommuting terms, applying the circuit
for each term once is not the same as evolving the full Hamiltonian. A
**product formula** replaces one difficult evolution, $e^{-iHt}$, by a finite
product of the exact circuits for the individual terms. In this
lesson, **Trotterization** is the umbrella name for using those finite product
formulas to approximate Hamiltonian evolution.

### The first-order product formula

Keep the Hamiltonian, prepared input, and total time from the Dynamics example
fixed. CUDA-Q Algorithms receives this Hamiltonian as the ordered Pauli-term
list

$$
0.4Z_0,\qquad -0.4Z_1,\qquad 0.6X_0X_1,\qquad 0.6Y_0Y_1.
$$

For understanding the error, group its adjacent commuting terms as two pieces,

$$
\begin{aligned}
H=A+B,\qquad
A&=0.4(Z_0-Z_1),\\
B&=0.6(X_0X_1+Y_0Y_1).
\end{aligned}
$$

The terms within each displayed piece commute, so the short circuits for
$e^{-iA\Delta t}$ and $e^{-iB\Delta t}$ are available. CUDA-Q's
preserve-input termwise sweep is algebraically equivalent to these grouped
formulas, but its resource report counts the individual, unmerged Pauli
rotations. The circuit for the full $e^{-i(A+B)\Delta t}$, however, is not a
single native gate.

First focus on **one short interval** of length $\Delta t$. The exact operation
and the simplest circuit approximation are

$$
\begin{aligned}
U_{\mathrm{exact}}(\Delta t)&=e^{-i(A+B)\Delta t},\\
S_1(\Delta t)&=e^{-iB\Delta t}e^{-iA\Delta t}.
\end{aligned}
$$

The two operations agree in their constant and linear terms. The first
difference is visible if we retain the next term:

$$
\begin{aligned}
U_{\mathrm{exact}}(\Delta t)
 &= I-i(A+B)\Delta t
 -\frac{A^2+AB+BA+B^2}{2}(\Delta t)^2+\cdots,\\
S_1(\Delta t)
 &= I-i(A+B)\Delta t
 -\left[\frac{A^2+B^2}{2}+BA\right](\Delta t)^2+\cdots.
\end{aligned}
$$

Their difference begins with

$$
S_1(\Delta t)-U_{\mathrm{exact}}(\Delta t)
=\frac{[A,B]}{2}(\Delta t)^2+\cdots.
$$

Here $[A,B]=AB-BA$ is the **commutator**. If $A$ and $B$ commute, every
commutator contribution vanishes and the separation is exact for every
$\Delta t$. If they do not, making $\Delta t$ smaller makes the leading
per-slice error smaller.

This is called a **first-order** formula because the exact operation and
$S_1(\Delta t)$ agree through the terms that are constant and linear in
$\Delta t$. Their first disagreement is proportional to $(\Delta t)^2$.

Now choose a fixed physical total time $t$ and divide it into $r$ slices,
$\Delta t=t/r$:

$$
\begin{aligned}
e^{-i(A+B)t}
 &= \left[U_{\mathrm{exact}}(t/r)\right]^r,\\
U_1(t;r)
 &= \left[S_1(t/r)\right]^r.
\end{aligned}
$$

Each short-step difference is proportional to $(t/r)^2$. Repeating $r$ short
steps gives the first-order error trend

$$
r\left(\frac{t}{r}\right)^2=\frac{t^2}{r}.
$$

So, at the same total time, more slices mean a smaller product-formula error
trend and more circuit work. This is a leading-order scaling estimate, not a
promise about every finite-time fidelity, which is why the next exercises
compare against an independent Dynamics reference.

![Trading one long product step for many shorter ones: an unavailable exact full evolution, one product step with a larger leading-error trend, and r repeated short product steps with a smaller leading-error trend proportional to t squared divided by r.](images/product-formula-slicing.png)

CUDA-Q Algorithms implements that repeated first-order formula directly:

```python
from cudaq_algorithms import trotter

from support.exchange_model import spin_hamiltonian
from support.trotter_support import configure_trotter_target

configure_trotter_target()
import cudaq

@cudaq.kernel
def prepare_input(q: cudaq.qview):
    x(q[0])

hamiltonian = spin_hamiltonian()
total_time, r = 2.0, 4
evolution = trotter.Trotter(hamiltonian)
circuit = evolution.kernel(
    time=total_time, steps=r, order=1, state_prep=prepare_input)
resources = evolution.resources(steps=r, order=1)
```

Here `time` is the original total time $t$, while `steps=r` sets
$\Delta t=t/r$. Exercise 4 uses CUDA-Q Dynamics to obtain the direct
population trajectory and final state for the original problem. At each
displayed time $\tau$, CUDA-Q Algorithms separately evaluates $U_1(\tau;r)$,
so its slice duration is $\tau/r$. Each curve is therefore a family of
endpoint approximations at fixed $r$; the final row is the comparison at the
stated physical total time. The script writes one plot of the
$P(q_1=1)$ curves and a second plot of the final metrics versus slice count;
its terminal table compares the final states and reports

$$
F=|\langle\psi_{\mathrm{Dynamics}}|\psi_{\mathrm{PF}}\rangle|^2
\qquad\text{and}\qquad
\left|P_{\mathrm{Dynamics}}(q_1=1)-P_{\mathrm{PF}}(q_1=1)\right|,
$$

as well as the maximum population error on the displayed grid and the full
`resources(...)` report for each value of $r$. These resources are logical
comparison proxies, not device-runtime estimates.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 4 — measure final-state error as slices change</h3>
<p>Answers to these questions are printed in the script’s output.</p>

<p>From <code>exercise/</code>, run <code>python 04_trotter_mechanics.py</code>.
It holds the original problem
fixed, runs CUDA-Q Dynamics as the reference, and compares first-order
product-formula trajectories with <code>r = 1, 2, 4, 8</code>. Open both
files it creates: <code>trotter_evolution.svg</code> shows the full observable
evolution, while <code>trotter_slice_error.svg</code> shows final fidelity and
final observable error versus slices. The terminal also reports the maximum
observable error on the displayed grid and labelled logical resource estimates.
<strong>Question:</strong> What do you gain, and what do you spend, when
<code>r</code> increases?</p>

</div>

[Exercise script](exercise/04_trotter_mechanics.py)

## Beyond the basic sliced formula

More slices are only one way to improve a product formula. A second approach
is to make one short step more accurate. For the same two pieces,
$H=A+B$, the symmetric second-order formula is

$$
S_2(\Delta t)=e^{-iA\Delta t/2}e^{-iB\Delta t}e^{-iA\Delta t/2}.
$$

The extra half step makes the circuit symmetric. Its constant, linear, and
quadratic terms agree with the exact evolution, so its leading short-step
difference is cubic in $\Delta t$. At fixed total time, the corresponding
error trend is $t^3/r^2$. Mathematically, this grouped formula has three
factors rather than two. CUDA-Q's unmerged termwise forward-and-reverse
half-sweep, however, reports twice as many raw Pauli rotations per slice as
first order. The better approximation therefore does not automatically win at
a fixed resource budget.

Other improvement levers are to increase the slice count, group commuting
terms before forming a product, choose a declared finite-step term arrangement,
use the built-in fourth-order formula, or design a custom composition. Each
changes either the approximation error, the circuit work, or both; none changes
the Hamiltonian or prepared input.

CUDA-Q Algorithms exposes this built-in choice directly:

```python
evolution = trotter.Trotter(hamiltonian)
second_order = evolution.kernel(
    time=total_time, steps=r, order=2, state_prep=prepare_input)
resources = evolution.resources(steps=r, order=2)
```

The built-in `order` choices are first, symmetric second, and fourth order.
The API also lets you choose and declare a term-ordering strategy when
constructing `Trotter`, supply state preparation, set the total time and slice
count, and obtain matched resource estimates. The `order` argument selects
only these built-in formulas; write an explicit `exp_pauli` sequence for a
custom formula.

<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid #76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Exercise 5 — compare a higher-order formula</h3>
<p>Answers to these questions are printed in the script’s output.</p>

<p>From <code>exercise/</code>, run
<code>python 05_advanced_product_formulas.py</code>. To make an equal-resource
comparison visible, it uses a separate small two-qubit transverse-field Ising
benchmark:</p>

$$
H=Z_0Z_1+X_0+X_1,
\qquad |\psi(0)\rangle=|++\rangle,
$$

<p>It reports the correlation $\langle Z_0Z_1\rangle$. For every slice count,
the solid first-order and dotted symmetric-second-order CUDA-Q Algorithms
trajectories use the same Hamiltonian, input, reporting grid, and CUDA-Q
Dynamics reference. The terminal table reports final fidelity, final
correlation error, raw Pauli rotations, and estimated CX count.
<strong>Question:</strong> Compare equal-resource pairs: symmetric second
order at <code>r</code> with first order at <code>2r</code>. Identify two
equal-resource pairs (four rows) where second order has higher final fidelity
and smaller correlation error without using more reported resources. Keep the
conclusion scoped to this Ising benchmark rather than generalizing it to the
exchange model.</p>

</div>

[Exercise script](exercise/05_advanced_product_formulas.py)

`trotter.apply_trotter(...)` inserts a built-in product formula on a live
register inside a larger kernel. For a Hamiltonian with no identity term, QPE
can use its controlled form inside a kernel (excerpt):

```text
cudaq.control(trotter.apply_trotter, counting_qubit,
              coefficients, words, total_time, slices, 2, system)
```

That controlled approximate evolution is the `U` used by QPE. If
$H=cI+H'$, `apply_trotter` implements only the product formula for $H'$: the
omitted $e^{-ict}$ is a global phase for one uncontrolled evolution but a
measurable relative phase in QPE's controlled circuit. Account for that phase
before using this pattern with an identity term. A custom formula uses a
different composition or explicit `exp_pauli` sequence in its place.

## Summary and key takeaways

- A Hamiltonian and prepared input define the physical question;
  product-formula settings change only its circuit approximation.
- First-order Trotterization replaces one inaccessible evolution with repeated
  short term evolutions. More slices reduce the leading error trend while
  increasing circuit work.
- CUDA-Q Dynamics supplies a direct numerical trajectory reference here;
  CUDA-Q Algorithms supplies the matched first- and higher-order circuits.
- Final-state fidelity, an observable trajectory, and a declared logical
  resource proxy answer different questions and should be reported together.
- Higher-order formulas, slice count, and the exact circuit sequence create an
  accuracy–resource trade-off. There is no universal best setting.

<div class="challenge" style="background-color: #eadcff; border-left: 6px solid #7b2cbf; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">

<h3>Group project — reproduce and improve a published Trotter simulation</h3>

<p><strong>Challenge.</strong> Select a research paper that uses a Trotter or
Suzuki–Trotter product formula to simulate a Hamiltonian. Implement a
tractable, clearly scoped instance in CUDA-Q Academic, reproduce one published
observable, trend, or benchmark, then search for a lower-error approximation
under a declared resource cap.</p>

<h4>Part 1 — literature reproduction</h4>
<ul>
<li><strong>Scope the source:</strong> cite the paper, state the Hamiltonian, input, observable, and time range, and identify exactly what published result you will reproduce. If you reduce the system size, explain what remains faithful and what no longer does.</li>
<li><strong>Build the benchmark:</strong> use CUDA-Q Dynamics or another independently converged numerical reference. Reproduce at least one qualitative feature and one quantitative value or trend from the source.</li>
</ul>

<h4>Part 2 — resource-capped agentic search</h4>
<ul>
<li><strong>Pre-register the task:</strong> freeze the Hamiltonian, input, reporting times, reference, error metric, and a cap such as raw Pauli rotations or estimated CX count.</li>
<li><strong>Define the objective:</strong> minimize the declared error subject to that cap. Keep a held-out set of times for the final comparison.</li>
<li><strong>Build the circuit test suite first:</strong> before searching, write reproducible tests that confirm a candidate uses the declared Hamiltonian, input, time, formula, and resource cap. Check simple limits that should be exact (for example, one term or commuting terms), state normalization and any stated conserved quantity, and agreement with the frozen reference on the validation grid. Include one intentionally incorrect angle, term order, or slice count that the tests reject.</li>
<li><strong>Use an agentic/autoresearch workflow safely:</strong> an agent may propose candidates—built-in orders, slice counts, permitted term arrangements, or a documented custom formula—but an experiment runner must evaluate every candidate and log its circuit description, resource API output, metrics, and keep/reject decision. The agent may not change the physics, reference, metric, or budget to obtain a better score.</li>
</ul>

<h4>Formula baseline</h4>
<p>Begin with the frozen
<a href="project/second_order_baseline.py"><code>second_order_baseline.py</code></a>.
It is the standalone symmetric-second-order branch taken from the
<a href="https://github.com/NVIDIA/cudaq-algorithms/blob/main/python/cudaq_algorithms/trotter.py#L114-L119">CUDA-Q Algorithms source</a>
under its Apache-2.0 license. Copy it before experimenting: retain the original
as the named baseline, then document every term sequence or composition changed
in a candidate. The baseline operates on a live register, so a team can add
its own state preparation, custom composition, and measurement around it.</p>

<h4>Deliverables</h4>
<ul>
<li><strong>Repository:</strong> one command for the reproduction, one for the capped search, the cited source, the unmodified second-order baseline plus named candidate copies, and a complete trial log.</li>
<li><strong>Report:</strong> source-to-model mapping, reproduction evidence, search objective and cap, circuit-test results, accuracy–resource frontier, best validation result, one rejected candidate, and limitations.</li>
<li><strong>Presentation:</strong> show the reproduced result, the best admissible candidate, and what the team independently verified from the agentic search.</li>
</ul>

<p>A successful project may conclude that no searched variant beats the
baseline under the cap. That negative result is valid evidence.</p>

</div>


## Grounding references

- S. Lloyd, [*Universal Quantum Simulators*](https://doi.org/10.1126/science.273.5278.1073) — the foundational digital-simulation argument for approximating local Hamiltonian evolution with elementary operations.
- [CUDA-Q Algorithms — Trotter product-formula simulation](https://nvidia.github.io/cudaq-algorithms/guide/trotter.html) — current `Trotter` controls, circuit construction, state preparation, resource estimates, and simulator-only state evolution.
- [CUDA-Q: Spin-Hamiltonian simulation](https://nvidia.github.io/cuda-quantum/latest/applications/python/hamiltonian_simulation.html) — an introductory CUDA-Q implementation that decomposes a Hamiltonian into Pauli evolutions.
- [IBM Quantum — product-formula background](https://quantum.cloud.ibm.com/docs/en/tutorials/multi-product-formula) — the one-step first-order formula and its repetition as shorter time slices.
- [CUDA-Q Dynamics](https://nvidia.github.io/cuda-quantum/latest/using/dynamics.html) — the `evolve` API used in the warm-up to track time-dependent observables.
- D. Barredo et al., [*Coherent Excitation Transfer in a Spin Chain of Three Rydberg Atoms*](https://arxiv.org/abs/1408.1055) — a physical realization of coherent transfer governed by an XY spin Hamiltonian.
- A. M. Childs et al., [*Theory of Trotter Error with Commutator Scaling*](https://doi.org/10.1103/PhysRevX.11.011020) — why commutators and structure matter to product-formula error.
