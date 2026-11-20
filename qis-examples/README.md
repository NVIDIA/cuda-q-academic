# Quantum Information Science Examples
This folder contains example code and explanations of foundational quantum algorithms often appearing in Quantum Information Science courses.  It is intended to complement quantum information science textbooks and courses, rather than being self-contained.

 ---
## Pre-requisites 
Learners should have familiarity with Jupyter notebooks and programming in Python and CUDA-Q.  It is assumed the reader has some familiarity already with quantum computation and is comfortable with braket notation and the concepts of qubits, quantum circuits, measurement, and circuit sampling. The  CUDA-Q Academic course entitled "[Quick Start to Quantum Computing with CUDA-Q](https://github.com/NVIDIA/cuda-q-academic/tree/main/quick-start-to-quantum)" provide a walkthrough of this prerequisite knowledge if the reader is new to quantum computing and CUDA-Q or needs refreshing.


---
## Notebooks
The Jupyter notebooks in this folder are designed to run in an environment with CUDA-Q and Python.  For instructions on how to install CUDA-Q on your machine, check out this [guide](https://nvidia.github.io/cuda-quantum/latest/using/quick_start.html#install-cuda-q).

Otherwise, explore our [Learning Pathways page](https://nvidia.github.io/cuda-q-academic/learningpath.html) for additional cloud-based options to run these notebooks.

## CUDA-Q Algorithms lessons

These lessons are authored in Markdown. Open the notebook to run and edit the examples in order. Keep the lesson folder together so the notebook can load its figures and Python helpers.

- Hamiltonian Evolution with Product Formulas · [Lesson](hamiltonian-simulation/lesson.md) · [Notebook](hamiltonian-simulation/lesson.ipynb)
- Block Encoding with Linear Combination of Unitaries · [Lesson](lcu-block-encoding/lesson.md) · [Notebook](lcu-block-encoding/lesson.ipynb)
- Quantum Walks · [Lesson](quantum-walks/lesson.md) · [Notebook](quantum-walks/lesson.ipynb)

After editing a lesson or exercise, regenerate its notebook from the repository root with `python utilities/lesson_to_notebook.py path/to/lesson.md`.
