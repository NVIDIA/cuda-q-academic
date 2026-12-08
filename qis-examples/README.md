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
> Some lessons use an **agentic-friendly format**. Open the lesson folder in VS Code or another editor to read `lesson.md` and run the Python exercises in `scripts/`. The lesson ends with an open-ended challenge you can tackle with a coding agent.
>
> CI builds a Jupyter notebook (`lesson.ipynb`) alongside the scripts in each [lesson artifact](../CONTRIBUTING.md#opening-the-generated-notebooks). Downloading the notebook requires GitLab project access with the Developer role or higher. In Colab, uncomment the setup cell to install CUDA-Q and download the lesson files.

**Example — Linear Combination of Unitaries (LCU)** · [Markdown lesson](lcu-block-encoding/lesson.md) · [Jupyter notebook](https://gitlab-master.nvidia.com/cuda-q-academic/cuda-q-academic/-/jobs/artifacts/new-cuda-q-algorithm-lessons/file/lesson-artifacts/qis-examples/lcu-block-encoding/lesson.html?job=test%3Anotebooks%3Amarkdown) · [Download .ipynb](https://gitlab-master.nvidia.com/cuda-q-academic/cuda-q-academic/-/jobs/artifacts/new-cuda-q-algorithm-lessons/raw/lesson-artifacts/qis-examples/lcu-block-encoding/lesson.ipynb?job=build%3Anotebooks%3Amarkdown)
