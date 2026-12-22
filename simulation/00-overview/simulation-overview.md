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

# Classical simulation for quantum computing

Classical simulation is a key part of developing both quantum computers and the algorithms that run on them. We can use classical computers to simulate the behavior of a quantum system, giving us a controlled setting in which to test ideas and investigate results before experimenting with quantum hardware. These calculations can also provide reference results for evaluating algorithms and testing models of the hardware itself. With GPU-accelerated simulation, we can investigate how an algorithm performs as we increase the number of qubits or the number of operations in the circuit.

**What You Will Explore:**

- Where classical simulation contributes across the quantum computing stack.
- What makes quantum simulation computationally challenging.
- How GPUs accelerate quantum simulation.
- How to run a quantum circuit on CPU and GPU simulators using NVIDIA CUDA-Q.

**Prerequisites:** Basic knowledge of qubits, quantum circuits, and Python. Familiarity with amplitudes is helpful. Section 2 includes a short recap.

**Key Terminology:**

- Quantum simulation
- State vector
- Amplitude
- Quantum kernel
- Execution target
- Shot

**CUDA-Q Syntax:** `@cudaq.kernel`, `cudaq.set_target`, `cudaq.sample`, `cudaq.run`.

### Environment

On NVIDIA Brev or in a local CUDA-Q environment, open the notebook in its lesson folder. If you already have the required packages and lesson files, skip the installation cell. In Google Colab, start with a fresh runtime and run the setup below.

> **Interactive figures:** Run each figure cell to explore it directly in the notebook.

<div style="background-color: #f9fff0; border-left: 6px solid #76b900; padding: 12px 15px 12px 20px; border-radius: 4px; margin: 15px 0; color: #333;">

**<span style="color: #76b900;">&#9889; GPU Required:</span>** Parts of this notebook require an NVIDIA GPU. Without one, follow the CPU-only comparison in section 5.

</div>

```python
## Instructions for Google Colab
## Uncomment the commands below and run this cell to install CUDA-Q
## and download the supporting files for this workbook.

#!pip install cudaq -q
#!curl -fsSL https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip -o cuda-q-academic.zip
#!unzip -oq cuda-q-academic.zip 'cuda-q-academic-main/simulation/00-overview/*'
#!cd cuda-q-academic-main/simulation/00-overview && cp -Rn widgets lesson_widgets.py ../../..
```

> **Note:** If you installed packages in the setup cell, restart the kernel before continuing (**Runtime → Restart session** in Colab, or **Kernel → Restart** in Jupyter).

## 1. Simulation as a tool for quantum computing

We can use simulation throughout the quantum computing stack, from testing an algorithm to modeling how a physical qubit responds to a control signal. Select a layer to explore an example. Turn on **Show software** to see which tools from NVIDIA’s quantum computing platform we can use at each layer.

```python tags=["lesson-widget"] lesson_widget="simulation-computing-stack"
from lesson_widgets import show_widget
show_widget("simulation-computing-stack")
```

Simulation supports the **co-design of quantum hardware and software**, and plays an important role in the development of fault-tolerant quantum computers. We can use simulation to predict how an algorithm will perform on real quantum hardware and investigate whether improving the hardware, changing the circuit, or adapting the error-correction procedure offers the greatest benefit.

If a simulation reveals that the accuracy of a quantum algorithm is particularly sensitive to errors in two-qubit gates, we could investigate whether improving the accuracy of these gates or adapting the circuit to use fewer of them would have a greater impact on the result. Simulation allows us to explore these tradeoffs before committing to changes in the hardware or software.

By introducing selected noise processes, we can also investigate differences between experimental measurements and our predictions, and test how these errors affect the results of an algorithm. For example, researchers from NVIDIA and Jülich Supercomputing Centre used 8,192 NVIDIA GH200 GPUs on JUPITER to investigate [how hardware imperfections affect the preparation of magic states](https://nvidia.github.io/cuda-quantum/blogs/blog/2026/10/19/jupiter-magic-state-simulation/). These states enable certain operations needed for universal fault-tolerant quantum computation. Studies like this help us connect errors in physical qubits to the accuracy and resource requirements of computations performed on error-corrected qubits.

Another important application of simulation data is in training AI models. The [NVIDIA Ising Decoding training framework](https://developer.nvidia.com/ising) uses cuStabilizer to generate simulated error-correction examples under a chosen noise model. Researchers use these examples to train neural networks to interpret error-correction measurements. For example, a trained neural network can identify and correct localized errors, reducing the work required by a subsequent decoder.

## 2. What makes simulation challenging?

### Memory requirements

For an ideal circuit starting with all qubits in $\lvert 0\rangle$, a **state vector** describes the state of the register as a list of complex numbers called **amplitudes**. For two qubits, the four entries correspond to the computational-basis states labeled `00`, `01`, `10`, and `11`. The squared magnitude of each amplitude gives the probability of measuring that bitstring.

In **state-vector simulation**, we store the full state vector, which requires $2^n$ complex numbers for $n$ qubits, and update the amplitudes as gates are applied. Storing every amplitude allows us to represent the complete quantum state to the precision of the numbers we use. Each additional qubit doubles the storage required, so the memory requirement grows exponentially.

When we use double precision, each complex amplitude occupies 16 bytes. The memory required to store the state vector is therefore

**State storage = 16 × 2ⁿ bytes**

```python tags=["lesson-widget"] lesson_widget="state-vector-storage"
from lesson_widgets import show_widget
show_widget("state-vector-storage")
```

At 30 qubits, the full state vector requires approximately 17.2 GB. Adding just two qubits increases this to 68.7 GB, more than twice the memory of a laptop with 32 GB of RAM. At 50 qubits, storing the state vector alone would require approximately 18 PB, exceeding the total GPU memory available on several of the world’s leading supercomputers.

Alternative simulation methods can exploit the structure of a quantum state or circuit, allowing us to scale simulations beyond the memory limitations of full state-vector simulation. **Tensor-network methods**, for example, represent states and operations using connected arrays of numbers. When only a few gates connect different parts of a circuit, we can often perform much of the calculation separately for each part and combine the results without ever storing the full state vector. A **matrix product state (MPS)** is a tensor network that arranges these arrays in a chain. Other representations such as a **density matrix** are useful when we want to model the effects of noise.

As we explore the methods in the figure, we can compare how well each suits the structure of our circuit, the result we want to calculate, and the accuracy we need within the computational resources available.

```python tags=["lesson-widget"] lesson_widget="simulation-methods"
from lesson_widgets import show_widget
show_widget("simulation-methods")
```



### Execution time and repeated evaluations

Memory capacity is just one constraint we need to consider. Adding more gates to a circuit at the same qubit count leaves the length of the state vector unchanged but can increase the computational work required.

Many quantum algorithms also require repeated circuit evaluations. In the quantum approximate optimization algorithm (QAOA), for example, a classical optimizer evaluates a circuit at different parameter settings. Evaluating 100 settings sequentially does not require 100 state vectors to be stored at once, but their execution times add up. A simulation may therefore fit in memory yet take too long to be useful. With sufficient computational resources, independent evaluations can be performed in parallel, reducing the overall execution time.

## 3. Accelerated quantum supercomputing

**Accelerated quantum supercomputing** brings together central processing units (CPUs), graphics processing units (GPUs), and quantum processing units (QPUs) to perform different parts of a computational workflow.

A **CPU** handles a broad mix of tasks, including program control and calculations that depend on the results of earlier steps. CPUs can also carry out work in parallel. A **GPU** devotes more of its hardware to **parallel processing**, which can increase throughput, the amount of work completed in a given time. A **QPU** performs quantum operations on physical qubits.

```python tags=["lesson-widget"] lesson_widget="cpu-gpu-comparison"
from lesson_widgets import show_widget
show_widget("cpu-gpu-comparison")
```

*The CPU and GPU illustrations are adapted from the [NVIDIA CPU/GPU comparison](https://blogs.nvidia.com/blog/whats-the-difference-between-a-cpu-and-a-gpu/).*

### GPUs in quantum computing

In a hybrid quantum-classical algorithm, for example, a CPU can manage an optimization loop while a GPU simulates the quantum circuit or a QPU executes it on quantum hardware. GPUs can also support the operation of quantum processors, including processing measurement data and decoding errors in real time. CUDA-Q allows us to develop hybrid quantum-classical applications that use these different computing resources within a single program.

```python tags=["lesson-widget"] lesson_widget="gpu-quantum-roles"
from lesson_widgets import show_widget
show_widget("gpu-quantum-roles")
```

*GPUs support simulation, integration with quantum processors, and AI methods for quantum computing.*

### Parallel work in simulation

We can use GPUs to accelerate the calculations within a single simulation or to run several independent simulations in parallel.

In state-vector simulation, applying a gate means calculating new values for the amplitudes that describe the quantum state. For example, applying a single-qubit gate to a 10-qubit register involves updating 512 pairs of amplitudes. Since each pair can be updated independently, a GPU can process many pairs in parallel. For a worked example, explore the amplitude-update groups in [Running and scaling quantum simulations with CUDA-Q](../01-running-and-scaling/running-and-scaling-quantum-simulations.ipynb). Tensor-network methods, including matrix product states (MPS), use matrix and tensor operations that GPUs can also accelerate.

We can also distribute independent circuit evaluations across GPUs, with each evaluation maintaining its own simulated state. In QAOA, for example, evaluating several candidate parameter settings in parallel can help an optimizer decide which settings to try next.

**Choose the simulation method and hardware together. The combination must deliver the accuracy you need within the time, memory, and computing resources you have.**

## 4. From quantum code to GPU simulation

In a CUDA-Q program, we can express a quantum circuit as a **quantum kernel** that supports classical control flow and arithmetic alongside quantum operations, and call that kernel from classical code. The [Quick Start workbooks](https://github.com/NVIDIA/cuda-q-academic/tree/main/quick-start-to-quantum) cover the basics of CUDA-Q programming.

### Preparing a GHZ state

To explore how we can simulate a quantum circuit using CUDA-Q, we will prepare a three-qubit **Greenberger–Horne–Zeilinger (GHZ) state**. GHZ states are entangled states that can be used to investigate correlations between qubits and assess the performance of quantum processors, and also play a role in quantum error correction.

In our GHZ circuit, we initialize all three qubits in $\lvert 0\rangle$. A Hadamard gate (H) places the first qubit into an equal superposition of $\lvert 0\rangle$ and $\lvert 1\rangle$. We then apply two controlled-X (CNOT) gates, from qubit 0 to qubit 1 and from qubit 1 to qubit 2.

```python tags=["lesson-widget"] lesson_widget="ghz-steps"
from lesson_widgets import show_widget
show_widget("ghz-steps")
```

As we step through the circuit, we can see how the two CNOT gates change the second term in the superposition from $\lvert100\rangle$ to $\lvert110\rangle$ and finally to $\lvert111\rangle$. Although three qubits have eight computational-basis states, the final state is an equal superposition of just two of them.

$$\lvert\mathrm{GHZ}\rangle = \frac{\lvert000\rangle + \lvert111\rangle}{\sqrt{2}}.$$

Measuring any individual qubit in the computational basis gives a random outcome, but the three measurement outcomes always agree.

The following kernel prepares a GHZ state on `n` qubits. `cudaq.qvector(n)` creates a register initialized to zero, `h` applies a Hadamard gate to the first qubit, and the loop applies a chain of controlled-X gates. Finally, `mz(reg)` measures the register in the computational basis.

```python
import cudaq


@cudaq.kernel
def ghz(n: int):
    reg = cudaq.qvector(n)
    h(reg[0])
    for i in range(n - 1):
        x.ctrl(reg[i], reg[i + 1])
    mz(reg)
```

In CUDA-Q, we use `cudaq.set_target()` to select a simulator or quantum hardware backend. When running a simulation, our choice of **simulation backend** determines how the computation is carried out. We can run the same circuit on a CPU or GPU simulator or submit it to a QPU for execution on quantum hardware.

For GPU simulation, **CUDA** provides the GPU computing platform, and [**cuQuantum**](https://developer.nvidia.com/cuquantum-sdk) provides specialized libraries for calculations such as state-vector updates and tensor-network operations.

## 5. Run the same circuit on CPU and GPU simulators

We will now use the three-qubit GHZ circuit from section 4 to check whether changing the simulator preserves the expected measurement distribution. We begin by selecting the CPU state-vector simulator and collecting 1,000 measurement samples, or **shots**. `cudaq.sample` returns the counts for each observed bitstring.

Before running the sampling call, consider what happens when we switch from the CPU simulator to the GPU simulator. **Which features of the measurement distribution would you expect to stay the same?**

*The recorded CPU and GPU sampling results are from CUDA-Q 0.17.0 on November 25, 2026. Rerunning these examples can give different counts.*

```python recorded_output="cpu-ghz-counts"
cudaq.set_target("qpp-cpu")
cpu_counts = cudaq.sample(ghz, 3, shots_count=1000)
print("CPU:", cpu_counts)
```

Check your prediction in the interactive GHZ sampling figure, then vary the number of shots to see how the counts change from one run to the next.

```python tags=["lesson-widget"] lesson_widget="ghz-counts"
from lesson_widgets import show_widget
show_widget("ghz-counts")
```

For this ideal circuit, the possible outcomes are `000` and `111`, each with probability one half. Because the outcome of each shot is random, collecting 1,000 samples does not guarantee that we will observe each outcome exactly 500 times. In the recorded CPU simulation, for example, we measured `000` 527 times and `111` 473 times.

If you have access to an NVIDIA GPU, select the GPU state-vector simulator and repeat the same sampling call. Otherwise, repeat the simulation on your CPU and compare your results with the recorded GPU output.

```python recorded_output="gpu-ghz-counts"
cudaq.set_target("nvidia", option="fp64")
gpu_counts = cudaq.sample(ghz, 3, shots_count=1000)
print("GPU:", gpu_counts)
```

Compare your CPU result with your own GPU result or the recorded GPU result.

- When switching from the CPU to the GPU simulator, which parts of the program change and which stay the same?
- Do both results agree with the predicted outcomes and probabilities?
- Why can the individual counts differ even when both simulations are correct?

We can also use `cudaq.run` to collect the value returned by a quantum kernel for each shot. In this example, we prepare the same three-qubit GHZ state and return the measurement outcome of the first qubit for each of ten shots.

```python
@cudaq.kernel
def ghz_measure() -> bool:
    q = cudaq.qvector(3)
    h(q[0])
    x.ctrl(q[0], q[1])
    x.ctrl(q[1], q[2])
    return mz(q[0])

cudaq.set_target("qpp-cpu")
print(cudaq.run(ghz_measure, shots_count=10))
```

Because the measurement outcomes of the three qubits are perfectly correlated in this ideal state, measuring the first qubit also tells us what we would expect to measure on the remaining two qubits in the computational basis.

Recall that storing the full state vector for 50 qubits requires approximately 18 PB of memory. However, even for a 50-qubit GHZ state, only two of its amplitudes are nonzero. This is an example of how exploiting the structure of a quantum state can allow us to represent it using considerably less memory.

We used the correlations in a GHZ state to predict which outcomes we should see and to check the results of our simulations. Changing the simulator preserves the ideal probabilities, even when the individual samples differ.

In [Running and scaling quantum simulations with CUDA-Q](../01-running-and-scaling/running-and-scaling-quantum-simulations.md), we use the same circuit to investigate how the choice of processor affects execution time and the size of the systems we can simulate.
