# Quantum Information Science Examples
This folder contains example code and explanations of foundational quantum algorithms often appearing in Quantum Information Science courses.  It is intended to complement quantum information science textbooks and courses, rather than being self-contained.

 ---
## Pre-requisites 
Learners should have familiarity with Jupyter notebooks and programming in Python and CUDA-Q.  It is assumed the reader has some familiarity already with quantum computation and is comfortable with braket notation and the concepts of qubits, quantum circuits, measurement, and circuit sampling. The  CUDA-Q Academic course entitled "[Quick Start to Quantum Computing with CUDA-Q](https://github.com/NVIDIA/cuda-q-academic/tree/main/quick-start-to-quantum)" provide a walkthrough of this prerequisite knowledge if the reader is new to quantum computing and CUDA-Q or needs refreshing.


---
## Notebooks
The Jupyter notebooks in this folder are designed to run in an environment with CUDA-Q and Python.  For instructions on how to install CUDA-Q on your machine, check out this [guide](https://nvidia.github.io/cuda-quantum/latest/using/quick_start.html#install-cuda-q).

Otherwise, explore our [Learning Pathways page](https://nvidia.github.io/cuda-q-academic/learningpath.html) for additional cloud-based options to run these notebooks.

> **Note**
>
> Some lessons, such as [Linear Combination of Unitaries (LCU)](lcu-block-encoding/lesson.md), use an **agentic-friendly format**. Open the lesson folder in VS Code or another editor to read `lesson.md` and run the Python exercises in `scripts/`. The lesson ends with an open-ended AI coding project that you complete with a coding agent.

| Lesson | Read the lesson | Open the notebook |
| --- | --- | --- |
| Hamiltonian Simulation with Product Formulas | [Markdown](hamiltonian-simulation/lesson.md) | [Jupyter notebook](hamiltonian-simulation/lesson.ipynb) |
| Block Encoding with a Linear Combination of Unitaries (LCU) | [Markdown](lcu-block-encoding/lesson.md) | [Jupyter notebook](lcu-block-encoding/lesson.ipynb) |
| Quantum Walks: Reading an Encoded Hamiltonian | [Markdown](quantum-walks/lesson.md) | [Jupyter notebook](quantum-walks/lesson.ipynb) |
