# Quantum Algorithm Simulation

Welcome to the quantum algorithm simulation learning path.

Simulation is central to quantum computing co-design. Before quantum hardware is available at scale, we use classical computers to develop algorithms, test ideas, generate reference results, and explore how hardware choices affect performance. This path explains how those simulations work, how GPUs accelerate and scale them, and how to choose the right simulation method for a given circuit and goal.

Start with the overview if you are new to simulation, go directly to running and scaling if you are comfortable with CUDA-Q kernels, or begin with Choosing the Right Simulator if you already know the basics and want to compare simulator families.

---
## Pre-requisites

Learners should be comfortable with Python and Jupyter notebooks and have basic quantum computing familiarity, including qubits, gates, circuits, bra-ket notation, and measurement. The overview and running-and-scaling lessons assume only this background. Choosing the Right Simulator also benefits from familiarity with expectation values and Pauli operators. The [Quick Start to Quantum Computing](../quick-start-to-quantum/) notebooks cover these foundations.

---
## Learning Objectives

* ***Understand the Role of Simulation:*** Describe where classical simulation contributes across the quantum computing stack and what makes quantum simulation computationally challenging.
* ***Run and Scale Simulations:*** Run circuits on CPU and GPU simulators with CUDA-Q, compare their performance, estimate the GPUs needed to store a state vector, and decide when to distribute one simulation across GPUs or run many simulations in parallel.
* ***Choose a Simulation Method:*** Compare state vector, tensor network, matrix product state, Pauli propagation, and stabilizer simulation, and analyze how memory footprint, observable access, contraction order, entanglement structure, and circuit class affect performance.

---
## Notebooks

The Jupyter notebooks in this folder are designed to run on GPUs in an environment with CUDA-Q and Python. The overview and running-and-scaling notebooks include CPU examples and supplied results for the GPU examples, so you can follow them without a GPU. Choosing the Right Simulator also requires `cudaq-qec`. For instructions on how to install CUDA-Q on your machine, check out this [guide](https://nvidia.github.io/cuda-quantum/latest/using/quick_start.html#install-cuda-q).

Otherwise, explore our [Learning Pathways page](https://nvidia.github.io/cuda-q-academic/learningpath.html) for additional cloud-based options to run these notebooks.

| Lesson | Level | What it covers | Open the lesson |
| --- | --- | --- | --- |
| Classical simulation for quantum computing | Intro | Where simulation fits in the quantum computing stack, why it is hard, and how to run a circuit on CPU and GPU simulators | [Open in Colab](https://colab.research.google.com/github/NVIDIA/cuda-q-academic/blob/main/simulation/00-overview/simulation-overview.ipynb) · [Jupyter notebook](00-overview/simulation-overview.ipynb) · [Markdown](00-overview/simulation-overview.md) |
| Running and scaling quantum simulations with CUDA-Q | Intermediate | Comparing CPU, single-GPU, and multi-GPU simulation times, and choosing between multi-GPU and multi-QPU execution | [Open in Colab](https://colab.research.google.com/github/NVIDIA/cuda-q-academic/blob/main/simulation/01-running-and-scaling/running-and-scaling-quantum-simulations.ipynb) · [Jupyter notebook](01-running-and-scaling/running-and-scaling-quantum-simulations.ipynb) · [Markdown](01-running-and-scaling/running-and-scaling-quantum-simulations.md) |
| Choosing the Right Simulator | Intermediate | State vector, tensor network, matrix product state, Pauli propagation, and stabilizer simulation, and the tradeoffs between them | [Jupyter notebook](01_simulation101.ipynb) |

### Solutions

* [Running and scaling quantum simulations with CUDA-Q — Solutions](01-running-and-scaling/solutions/running-and-scaling-quantum-simulations_solutions.ipynb) · [Open in Colab](https://colab.research.google.com/github/NVIDIA/cuda-q-academic/blob/main/simulation/01-running-and-scaling/solutions/running-and-scaling-quantum-simulations_solutions.ipynb) · [Markdown](01-running-and-scaling/solutions/running-and-scaling-quantum-simulations_solutions.md)
* [Choosing the Right Simulator — Solutions](solutions/01_simulation101_solutions.ipynb) - worked reference implementation for every exercise in the Choosing the Right Simulator notebook.
