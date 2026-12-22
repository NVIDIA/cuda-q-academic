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

# Running and scaling quantum simulations with CUDA-Q

**What You Will Do:**

- Compare the time taken to run quantum simulations on a CPU, a single GPU, and multiple GPUs.
- Explain why a GPU can accelerate a simulation and when a CPU may be faster.
- Estimate how many GPUs you need to store a state vector.
- Decide when to share one simulation across GPUs and when to run several simulations in parallel.

**Prerequisites:** Familiarity with quantum circuits, amplitudes, Python, and NVIDIA CUDA-Q kernels. The [Quick Start workbooks](https://github.com/NVIDIA/cuda-q-academic/tree/main/quick-start-to-quantum) cover these foundations. We use ideal state-vector simulation.

**Recommended Background:** [Classical simulation for quantum computing](../00-overview/simulation-overview.md) explains the motivation, simulation methods, and CPU/GPU roles. You can start here if you are already familiar with these topics.

**Key Terminology:**

- Full state vector
- Circuit evaluation
- Speedup
- Multi-GPU (MGPU)
- Multi-QPU (MQPU)

**CUDA-Q Syntax:** `cudaq.set_target`, `cudaq.get_state`, `cudaq.sample`, `cudaq.observe`, `cudaq.observe_async`.

**Solutions:** [Worked solutions](solutions/running-and-scaling-quantum-simulations_solutions.ipynb).

### Environment

You can run this notebook in an existing CUDA-Q environment, such as [NVIDIA Brev](https://github.com/NVIDIA/cuda-q-academic/blob/main/README.md#how-to-run), or follow the setup instructions for Google Colab. If you already have the required packages installed, you can skip the installation step.

In Google Colab, run the file download commands below even if the packages are already installed. In an existing environment, open the notebook from its lesson folder.

> **Interactive figures:** Run each figure cell to explore it directly in the notebook.

<div style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 12px 15px 12px 20px; border-radius: 4px; margin: 15px 0; color: #333;">

**<span style="color: #76b900;">&#9889; GPU Required:</span>** Parts of this notebook require an NVIDIA GPU. You can run the CPU examples and analyze the supplied measurements without one. Skip the MQPU code cell in section 6.

</div>

```python
## Instructions for Google Colab
## Uncomment the commands below and run this cell to install CUDA-Q
## and download the supporting files for this workbook.

#!pip install cudaq numpy matplotlib -q
#!curl -fsSL https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip -o cuda-q-academic.zip
#!unzip -oq cuda-q-academic.zip 'cuda-q-academic-main/simulation/01-running-and-scaling/*'
#!cd cuda-q-academic-main/simulation/01-running-and-scaling && cp -Rn widgets lesson_widgets.py lesson-figures scripts review-data extensions ../../..
```

> **Note:** If you installed packages in the setup cell, restart the kernel before continuing (**Runtime → Restart session** in Colab, or **Kernel → Restart** in Jupyter).

One GPU is sufficient for the timing and MQPU code examples. To run the distributed GHZ example across multiple GPUs, follow the [MPI setup instructions](extensions/MGPU_RUN.md).

### How hardware affects simulation size and runtime

In [Classical simulation for quantum computing](../00-overview/simulation-overview.md), we explored how the memory required to store a full state vector doubles with each additional qubit. Even when a simulation fits within the available memory, applying large numbers of gates or repeatedly evaluating a circuit can make a calculation too slow to be practically useful.

GPUs can reduce execution time by performing operations such as updating many pairs of amplitudes in parallel. If the state vector is too large to fit on one GPU, we can also distribute it across several GPUs. In CUDA-Q, our choice of simulation backend determines how we use these resources and can therefore affect both the size of the simulations we can run and the time needed to complete them.

In this lesson, we start by running the same circuit on a CPU and a GPU to compare execution times. We then explore two ways to use multiple GPUs: distributing one simulated state across them, or running independent circuit evaluations concurrently.

## 1. Simulating a GHZ state

We begin with the **Greenberger–Horne–Zeilinger (GHZ) state** introduced in [Classical simulation for quantum computing](../00-overview/simulation-overview.md). Starting with all $n$ qubits in $\lvert0\rangle$, we apply a Hadamard gate to the first qubit followed by a chain of $n-1$ controlled-X (CNOT) gates. This prepares an equal superposition of the all-zero and all-one states.

$$
\lvert\mathrm{GHZ}_n\rangle = \frac{1}{\sqrt{2}}\left(\lvert00\ldots0\rangle + \lvert11\ldots1\rangle\right).
$$

In the previous workbook, we explicitly measured the qubits using `mz`. Each measurement of the three qubits gave us either `000` or `111`. Here, we omit `mz` so that we can inspect the amplitudes of both states in the superposition before measurement.

The `ghz` kernel prepares a GHZ state on `n` qubits. We start with the CPU simulation backend, `qpp-cpu`, and use `cudaq.get_state` to retrieve the simulated three-qubit state. When we then call `cudaq.sample`, CUDA-Q automatically measures the qubits at the end of the circuit and returns the counts for 1,000 shots.

```python recorded_output="ghz-state"
import cudaq

@cudaq.kernel
def ghz(n: int):
    q = cudaq.qvector(n)
    h(q[0])
    for i in range(n - 1):
        x.ctrl(q[i], q[i + 1])

cudaq.set_target("qpp-cpu")
print(cudaq.draw(ghz, 3))
state = cudaq.get_state(ghz, 3)
print(state)

counts = cudaq.sample(ghz, 3, shots_count=1_000)
print(counts)
```

Of the eight amplitudes in our three-qubit state vector, only the first and last are nonzero. Both are approximately 0.707, so squaring the magnitude of each amplitude gives us a probability of one half ($0.707^2 \approx 0.5$) for each outcome, `000` and `111`.

The **full state vector** stores every amplitude, including zeros. Each additional qubit doubles the number of amplitudes in our GHZ state, even though only two remain nonzero. We can also use `cudaq.get_state` to inspect the amplitudes of a GPU simulation using the `nvidia` state-vector backend. However, retrieving the full state vector can itself become computationally expensive as the number of qubits increases.

<a id="parallel-amplitude-updates"></a>

## 2. Parallel work within a state-vector update

GPUs can accelerate state-vector simulation by performing many calculations in parallel. To see where this parallel work comes from, consider the Hadamard gate at the start of our GHZ circuit.

The gate acts on qubit 0, represented by the leftmost digit in the amplitude-pairing figure. We therefore pair `000` with `100` because only the first digit changes. The Hadamard gate combines the amplitudes of these two states to calculate their new values.

Use the same rule to find the partner of `001`, then compare updating the four pairs one at a time and together.

```python tags=["lesson-widget"] lesson_widget="h-pair-updates"
from lesson_widgets import show_widget
show_widget("h-pair-updates")
```

Each amplitude belongs to just one pair, so updating one pair has no effect on the calculation for any other pair. This allows us to update all four pairs in parallel.

<div class="lesson-exercise" style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 15px; border-radius: 4px; color: #333;">

**<span style="color: #487a00; font-size: 1.17em;">Exercise 1: Identify the amplitude pairs</span>**

Use the groups shown in the figure to identify the four pairs of amplitudes. The entries in the state vector are numbered from 0 to 7, so the first pair, `000` and `100`, corresponds to indices `[0, 4]`. Which three pairs are missing?

Replace `None` in `pair_indices` with a NumPy array containing all four pairs, one per row, or ask your coding agent to enter the pairs you identified. Put the index with qubit 0 equal to `0` first in each row.

Run the cell and compare the result with the amplitudes shown after the Hadamard gate in the amplitude-pairing figure. Why can we update the four pairs independently? Can we also apply the two CNOT gates independently?

</div>

```python
import numpy as np

amplitudes = np.zeros(8, dtype=complex)
amplitudes[0] = 1
gate = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
pair_indices = None  # Replace with np.array([[0, 4], ...]) using all four pairs.

if pair_indices is None:
    print("Fill in pair_indices, then run this cell again.")
else:
    previous_pairs = amplitudes[pair_indices]
    updated_pairs = previous_pairs @ gate.T
    updated_state = amplitudes.copy()
    updated_state[pair_indices] = updated_pairs
    print(updated_state)
```

The matrix multiplication applies the Hadamard gate to all four pairs, which can be updated in parallel. With each additional qubit, the number of pairs doubles, giving a GPU more independent calculations to perform. We will now measure how this affects simulation time on a CPU and a GPU.

## 3. Measuring the same circuit on CPU and GPU

To investigate how simulation time changes as we increase the number of qubits, we run the same GHZ circuit on a CPU and a GPU, requesting 10,000 measurement samples in each case. As the first execution of a circuit can include additional time for compilation and initialization, we perform one warm-up run before measuring the median execution time of three subsequent runs.

We define a function, `median_seconds`, which we can reuse to time different calculations throughout this workbook.

```python
from statistics import median
from time import perf_counter

def median_seconds(call):
    call()  # Warm up before timing.
    durations = []
    for _ in range(3):
        start = perf_counter()
        call()
        durations.append(perf_counter() - start)
    return median(durations)
```

The timing loop reports the median sampling time for each available simulator. If you are using a CPU only, you can compare your results with the GPU measurements in the GHZ timing figure.

```python

targets = ["qpp-cpu"]
if cudaq.has_target("nvidia") and cudaq.num_available_gpus() > 0:
    targets.append("nvidia")

timings = {}
for target in targets:
    if target == "nvidia":
        cudaq.set_target(target, option="fp64")
    else:
        cudaq.set_target(target)
    timings[target] = []
    for n in [3, 6, 9, 12, 15, 18, 20]:
        seconds = median_seconds(
            lambda: cudaq.sample(ghz, n, shots_count=10_000))
        timings[target].append((n, seconds))
        print(f"{target}, {n} qubits: {seconds * 1000:.3f} ms")
```

### Reference measurements on one L4

Here we compare an Intel Xeon CPU using one or 48 threads with a single NVIDIA L4 GPU. The figure shows the median sampling time and the GPU speedup, calculated by dividing the CPU time by the GPU time.

```python tags=["lesson-widget"] lesson_widget="ghz-timings"
from lesson_widgets import show_widget
show_widget("ghz-timings")
```

*Each point had a 60-second time budget covering startup, warm-up, and all three timed calls. The whiskers show the shortest and longest times. The CPU curves end where the runs exceeded this time budget.*

The L4 was faster at every qubit count for which we completed both CPU and GPU measurements. We will now explore how the choice of circuit affects this comparison.

## 4. How circuit structure and output affect simulation performance

For two different circuits acting on the same number of qubits, storing the full state vector requires the same amount of memory at a given precision. However, the time needed to simulate them can differ considerably depending on the number and type of gates applied and the result we want to calculate. To investigate how these differences affect performance, we will compare our GHZ circuit with two commonly used quantum algorithms.

The **quantum Fourier transform (QFT)** is a key component of quantum algorithms such as [quantum phase estimation](https://github.com/NVIDIA/cuda-q-academic/blob/main/chemistry-simulations/qpe.ipynb), which can be used to estimate molecular energies. Unlike our GHZ circuit, the QFT applies a series of Hadamard gates and controlled phase rotations, with the number of gates increasing quadratically with the number of qubits. Some gates can be applied simultaneously, while others depend on the results of earlier operations. The number of successive layers of gates required to execute a circuit is known as its **circuit depth**.

So far, we have measured how long it takes to generate measurement samples. However, many quantum algorithms require us to calculate other quantities. In the **quantum approximate optimization algorithm (QAOA)**, for example, we can calculate an expectation value to assess the quality of a proposed solution to an optimization problem.

```python tags=["lesson-widget"] lesson_widget="workload-comparison"
from lesson_widgets import show_widget
show_widget("workload-comparison")
```

### Explore the CUDA-Q implementations

For GHZ and QFT, we measure the time taken to generate measurement samples using `cudaq.sample`, as we did in section 3. For QAOA, we instead measure the time taken to calculate the expected cut score for a particular set of angles.

Expand the circuit examples and run the cells for your chosen comparison. Each example uses four qubits on the CPU.

**GHZ state preparation**

```python tags=["widget-kernel"]
@cudaq.kernel
def ghz(n: int):
    q = cudaq.qvector(n)
    h(q[0])
    for i in range(n - 1):
        x.ctrl(q[i], q[i + 1])
```

```python tags=["widget-call"]
cudaq.set_target("qpp-cpu")
print(cudaq.sample(ghz, 4, shots_count=10_000))
```

**Quantum Fourier transform (QFT)**

```python tags=["widget-kernel"]
@cudaq.kernel
def qft(n: int, basis: int):
    q = cudaq.qvector(n)
    for i in range(n):
        if (basis >> (n - 1 - i)) & 1:
            x(q[i])
    for i in range(n):
        h(q[i])
        for j in range(i + 1, n):
            r1.ctrl(6.283185307179586 / (2.0 ** (j - i + 1)), q[j], q[i])
    for i in range(n // 2):
        swap(q[i], q[n - 1 - i])
```

```python tags=["widget-call"]
cudaq.set_target("qpp-cpu")
print(cudaq.sample(qft, 4, 1, shots_count=10_000))
```

**Quantum approximate optimization algorithm (QAOA)**

```python tags=["widget-kernel"]
@cudaq.kernel
def qaoa(n: int, gammas: list[float], betas: list[float]):
    q = cudaq.qvector(n)
    h(q)
    for layer in range(len(gammas)):
        for i in range(n):
            x.ctrl(q[i], q[(i + 1) % n])
            rz(-gammas[layer], q[(i + 1) % n])
            x.ctrl(q[i], q[(i + 1) % n])
        for i in range(n):
            rx(2.0 * betas[layer], q[i])

def ring_cost(n):
    cost = 0.0 * cudaq.spin.i(0)
    for i in range(n):
        cost += 0.5 * (
            cudaq.spin.i(i) - cudaq.spin.z(i) * cudaq.spin.z((i + 1) % n)
        )
    return cost
```

For the Max-Cut problem, we divide the vertices of a ring into two groups. The cost operator `ring_cost(4)` counts the edges connecting the two groups in a four-vertex ring. We use one saved set of angles, with one `gamma` and one `beta` for each of the ten layers. `cudaq.observe` returns a result object, from which we extract the expected cut score using `.expectation()`.

```python tags=["widget-call"] recorded_output="qaoa-expectation"
import json
from pathlib import Path

data = Path("review-data")
if not data.is_dir():
    data = Path("../review-data")
settings = json.loads((data / "parameters.json").read_text())["sets"]

cudaq.set_target("qpp-cpu")
gammas = settings[0]["gammas"][:10]
betas = settings[0]["betas"][:10]
expectation = cudaq.observe(qaoa, ring_cost(4), 4, gammas, betas).expectation()
print(expectation)
```

<div class="lesson-exercise" style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 15px; border-radius: 4px; color: #333;">

**<span style="color: #487a00; font-size: 1.17em;">Exercise 2: Compare simulation workloads</span>**

Choose one of the following comparisons and predict the outcome before measuring.

- **Circuit structure:** Compare the execution times of GHZ and QFT at matching qubit counts on the same processor.
- **Processor choice:** Choose GHZ, QFT or QAOA and compare execution times on a CPU and GPU.

If you do not have access to a GPU, use the [supplied measurements](review-data/cpu_gpu_workload_timings.csv) to investigate the second comparison. Choose one CPU thread count and compare the median times at matching qubit counts.

Adapt the timing loop from section 3 for your chosen comparison. For GHZ and QFT, request 10,000 samples at each qubit count, setting the QFT kernel’s `basis` argument to `1` to prepare the input state `00…01`. For QAOA, use `cudaq.observe` to calculate the expected cut score with the same ten layers and saved angles on the CPU and GPU.

Check your calculation on a small circuit before timing it, then plot your results and explain what you observe. If you use a coding agent to adapt the loop, check that it has kept the circuit and requested output consistent when comparing processors.

What does your comparison tell you about choosing hardware for a particular workload and qubit count?

</div>

![CPU and one L4 across GHZ, 10-layer QAOA, and QFT, with separate panels for the different requested calculations.](lesson-figures/p02_cpu_gpu_workloads.png)

*Compare simulators within panels: GHZ/QFT request samples; QAOA requests an exact expectation. These are different calculations.*

At 12 qubits, simulating the QFT circuit took approximately 158 milliseconds on a single CPU thread, compared with 25 milliseconds for the GHZ circuit. Although both state vectors contain 4,096 amplitudes, the QFT circuit requires considerably more gate operations.

In the GHZ example, the GPU was faster at every register size we could compare. For QAOA, a single CPU thread was faster at three and four qubits, while the GPU was faster at six. For small calculations, the time taken to launch work on a GPU can outweigh the time saved by performing it in parallel. Even at the same qubit count, the best choice of processor can therefore change with the calculation we ask it to perform.

## 5. Scaling one simulation across multiple GPUs

In state-vector simulation, when the state vector exceeds the memory available on one GPU, [**multi-GPU (MGPU) simulation**](https://nvidia.github.io/cuda-quantum/0.17.0/using/backends/sims/svsims.html#multi-gpu-multi-node) allows us to distribute it across several GPUs. This can significantly increase the size of the systems we can simulate, although exchanging data between GPUs takes time and can increase the overall runtime.

We can use the same GHZ kernel and sampling call as before. The key change in the [GHZ script](scripts/mgpu.py) is to select the `mgpu` option. We use the **Message Passing Interface (MPI)** to coordinate one process per GPU.

> ```python
> cudaq.mpi.initialize()
> try:
>     cudaq.set_target("nvidia", option="fp64,mgpu")
>     counts = cudaq.sample(ghz, 12, shots_count=10_000)
> finally:
>     cudaq.mpi.finalize()
> ```

To run the script on two GPUs, use the following command in a terminal from the lesson folder. The distribution threshold determines when the simulator shares the state across GPUs. We lower it from 25 to 10 qubits so that even this 12-qubit example uses both GPUs.

> ```bash
> CUDAQ_MGPU_NQUBITS_THRESH=10 mpiexec -np 2 python3 scripts/mgpu.py --mgpu
> ```

The [optional run instructions](extensions/MGPU_RUN.md) cover the environment setup and commands for one, two, or four GPUs.

<div class="lesson-exercise" style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 15px; border-radius: 4px; color: #333;">

**<span style="color: #487a00; font-size: 1.17em;">Exercise 3: Explore simulation capacity</span>**

You have access to four NVIDIA L4 GPUs with 24 GB of memory each. How many would you need to simulate a 32-qubit GHZ circuit?

Assume each amplitude occupies 16 bytes in double precision (`fp64`). Use the $2^n$ amplitudes in an $n$-qubit state vector to calculate the storage required in GB for 30, 31, and 32 qubits. Predict the smallest number of GPUs you could use for each simulation from the available configurations of one, two, or four GPUs.

Use the [supplied GHZ measurements](review-data/ghz_mgpu_capacity.csv) to plot the largest completed simulation for each GPU count. How closely do the results match your predictions? Why might a simulation need more memory than the state vector alone?

**Optional CPU exercise.** Suppose we replace the GHZ circuit with a QFT circuit acting on the same number of qubits. Would your estimates for storing the full state vector change? Revisit the four-qubit circuits in section 4, then compare the 12-qubit GHZ and QFT timings for a single CPU thread. Would you expect the two circuits to take the same time to simulate? Explain your reasoning.

**Optional GPU exercise.** Run the 12-qubit GHZ example using the [MPI instructions](extensions/MGPU_RUN.md). Check that the only outcomes are the all-zero and all-one bitstrings and that their counts are approximately equal.

</div>

![GHZ timings and outcome records for one, two, and four L4s. Completed widths reach 30, 31, and 32 qubits respectively.](lesson-figures/p04_ghz_capacity.png)

Using a single NVIDIA L4 GPU, we were able to simulate a 30-qubit GHZ circuit. Increasing the number of GPUs to two allowed us to simulate 31 qubits, while four GPUs allowed us to reach 32 qubits.

**Doubling the available GPU memory allowed us to simulate just one additional qubit.** This follows directly from the exponential growth in the size of the state vector. These measurements used one host. We can also distribute a state across multiple nodes.

A 30-qubit state vector requires approximately 17.2 GB of memory. If we distribute the state evenly across four GPUs, we would expect each GPU to store approximately 4.3 GB of the state vector, excluding the working memory needed to perform the calculation. We can use `nvidia-smi` to monitor the memory used by each GPU while the simulation is running. Run the following command in a second terminal.

> ```bash
> nvidia-smi --query-gpu=index,memory.used,memory.total --format=csv
> ```

The following figure compares GPU memory use when simulating the same GHZ circuit on a single NVIDIA L4 and across four L4 GPUs using MGPU. You can inspect the [measurements for each GPU](review-data/ghz_gpu_memory.csv).

![Measured GHZ memory use on one L4 and the highest per-GPU median across four L4s using MGPU, from 24 qubits onward, on a 0–20 GB axis. Each GPU has a capacity of 24.15 GB.](lesson-figures/p07_ghz_gpu_memory.png)

At 30 qubits, the simulation used approximately 17.45 GB of GPU memory on a single L4. Distributing the same state across four GPUs reduced memory use to approximately 4.6 GB on each of three GPUs and 5.2 GB on GPU 0, where all four MPI processes allocated additional memory. The MGPU curve shows the highest median memory use across the four GPUs.

## 6. Running circuit evaluations in parallel with MQPU

In the previous section, we distributed a single state vector across multiple GPUs to simulate a larger quantum system. However, many quantum algorithms require us to evaluate the same circuit repeatedly using different parameters.

Consider the QAOA circuit introduced in section 4. Here, we use QAOA to explore solutions to the [Max-Cut problem](https://github.com/NVIDIA/cuda-q-academic/blob/main/qaoa-for-max-cut/01_Max-Cut-with-QAOA.ipynb). We divide the vertices of a ring into two groups and try to maximize the number of edges connecting them. A classical optimizer adjusts the circuit parameters to improve the expected cut score.

If you skipped the QAOA example in section 4, run both cells under **Quantum approximate optimization algorithm (QAOA)** before continuing. They define the circuit and cost operator, load the saved parameter settings and calculate the expected cut score on the CPU.

For the four-qubit ring, the expected cut score is approximately 2.26 out of a possible 4. We will now evaluate 20 different parameter settings. Each setting specifies the angles for all ten layers of the circuit. Since we have chosen these settings in advance, the evaluations are independent and can be distributed across multiple GPUs.

CUDA-Q's [multi-QPU (MQPU) model](https://nvidia.github.io/cuda-quantum/0.17.0/using/backends/sims/mqpusims.html) supports parallel work across quantum processing units (QPUs), including GPU-backed simulators. Here, each GPU simulates one QPU and stores a complete state vector, so each evaluation must fit on a single GPU. During an optimization, we may need to wait for the results of one batch before choosing the next set of angles.

### Submit independent evaluations and collect their results

We will use the 12-qubit QAOA circuit and 20 saved parameter settings. `cudaq.observe_async` lets us submit an evaluation and continue without waiting for the result. It returns a **future**, which we use to retrieve the result once we have submitted all 20 evaluations. If you are working without a GPU, skip this cell and explore the timing results for the 20 QAOA evaluations.

```python
cudaq.set_target("nvidia", option="fp64,mqpu")
qpu_count = cudaq.get_target().num_qpus()

n = 12
cost = ring_cost(n)
parameters = [(s["gammas"][:10], s["betas"][:10]) for s in settings[:20]]
futures = [
    cudaq.observe_async(qaoa, cost, n, gammas, betas,
                        qpu_id=i % qpu_count)
    for i, (gammas, betas) in enumerate(parameters)
]
values = [future.get().expectation() for future in futures]
print(values)
```

With four GPUs available, the first four evaluations are assigned to GPUs 0, 1, 2, and 3. The fifth is assigned to GPU 0 again, and the process repeats until each GPU has been assigned five evaluations. The expression `i % qpu_count` implements this assignment. On a single-GPU runtime, the same code uses one simulated QPU.

Calling `.get()` on each future retrieves the result, waiting if necessary, and `.expectation()` extracts the expected cut score as in section 4. We collect the results in the same order as the parameter settings.

Each of our 20 QAOA evaluations fits on a single GPU. With four GPUs available, we could therefore distribute each evaluation across all four GPUs using MGPU, or assign five independent evaluations to each GPU using MQPU.

The following figure compares the time taken to complete all 20 evaluations using each approach with the time taken on a single GPU.

![Twenty matched QAOA evaluations run sequentially on one GPU, using distributed MGPU states, or on independent GPU-backed simulators.](lesson-figures/p05_qaoa_execution_modes.png)

*Each batch contains 20 expectation values calculated directly from the simulated states. Markers show the median of three batches after warm-up, and whiskers show the range. For MGPU, we configured the simulator to distribute the state across GPUs at every qubit count. [Saved outputs](review-data/paired_qaoa_outputs.json) · [Batch timings](review-data/plots/figures/p05_qaoa_execution_modes.json)*

At higher qubit counts, sharing each evaluation across GPUs with MGPU reduced runtime compared with one GPU, reaching a 2.07× speedup with four GPUs at 24 qubits. As the state vector grows, there is more work to share, so the time saved can outweigh the cost of communication between GPUs.

In this case, MQPU completed the batch faster still by splitting the 20 independent evaluations across those same four GPUs, five per GPU, giving a 3.97× speedup over one GPU. The smaller MGPU cases took longer than one GPU, showing why adding GPUs needs to be matched to the workload.

These timings exclude initial startup and warm-up; those costs also matter when choosing a method for a one-off calculation.

In the [optional batch-size study](extensions/MQPU_BATCH_SIZE.md), we explore how the benefit of using multiple GPUs changes as we increase the number of parameter settings.

## 7. Choosing a configuration for your workload

The most effective way to use additional GPUs depends on the calculation we want to perform. When a state vector exceeds the memory available on a single GPU, MGPU allows us to distribute it across several GPUs. When individual simulations fit on one GPU, MQPU allows us to reduce the overall execution time by running independent evaluations in parallel.

However, even when we distribute a state vector across multiple GPUs, the memory required still doubles with each additional qubit. Changing the way we represent a quantum state or circuit can make larger simulations possible on the same hardware.

```python tags=["lesson-widget"] lesson_widget="configuration-summary"
from lesson_widgets import show_widget
show_widget("configuration-summary")
```

<div class="lesson-exercise" style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 15px; border-radius: 4px; color: #333;">

**<span style="color: #487a00; font-size: 1.17em;">Exercise 4: Recommend a configuration</span>**

Choose one calculation from this workbook. Suppose you have access to a CPU and up to four NVIDIA L4 GPUs. Which configuration would you choose to minimize execution time while meeting the memory requirements of your simulation?

Use the supplied measurements to justify your choice. How might your recommendation change if you increased the number of qubits or the number of independent circuit evaluations?

**Try it on your hardware.** Adapt the ten-layer QAOA example from section 4 to run on eight qubits. Use the first 20 parameter settings from `settings` and time the whole batch with `median_seconds` from section 3, including the time taken to retrieve the results.

- **CPU only:** Time one evaluation and use it to predict how long all 20 will take. Run them in sequence. How close was your estimate?
- **One GPU:** Run the 20 evaluations in sequence on the CPU and then on the GPU. Which completes the batch faster?
- **Multiple GPUs:** In the MQPU example from section 6, set `n = 8` and compare assigning every evaluation to GPU 0 with distributing them across all available GPUs. How much time do you save, if any?

When comparing configurations, check that the expected cut scores agree for each parameter setting.

**Optional extension.** Compare the [allocated GPU-hours](extensions/GPU_TIME.md) for two configurations. Does the fastest configuration also use the fewest GPU-hours?

</div>
