# Chemistry Simulations
This collection of notebooks explores techniques for calculating molecular ground state energies, a fundamental problem in the field. The notebooks offer a deep dive into implementing several approaches including ADAPT-VQE, Krylov subspace methods, QPE, and QM/MM. The notebooks can be completed in any order, though there are a couple of exercises that assume you are completing them in the suggested order. Learners who need an introduction to VQE should first complete [Quick Start to Quantum lesson 04](../quick-start-to-quantum/04_quick_start_to_quantum.ipynb).

*Pre-requisites:* Learners should have familiarity with Jupyter notebooks and programming in Python and CUDA-Q. Since these notebooks cover chemistry and materials science simulations, domain knowledge is helpful. It is assumed the reader has some familiarity already with quantum computation and is comfortable with braket notation and the concepts of qubits, quantum circuits, measurement, and circuit sampling. The CUDA-Q Academic course entitled "Quick Start to Quantum Computing with CUDA-Q" provide a walkthrough of this prerequisite CUDA-Q knowledge if the reader is new to quantum computing and CUDA-Q or needs refreshing.

## Notebooks
The Jupyter notebooks in this folder are designed to run on GPUs in an environment with CUDA-Q and Python.  For instructions on how to install CUDA-Q on your machine, check out this [guide](https://nvidia.github.io/cuda-quantum/latest/using/quick_start.html#install-cuda-q).

Otherwise, explore our [Learning Pathways page](https://nvidia.github.io/cuda-q-academic/learningpath.html) for additional cloud-based options to run these notebooks.

> **Note**
>
> Some lessons use an **agentic-friendly format**. Open the lesson folder in VS Code or another editor to read `lesson.md` and run the Python exercises in `scripts/`. The lesson ends with an open-ended challenge you can tackle with a coding agent.
>
> CI builds a Jupyter notebook (`lesson.ipynb`) alongside the scripts in each [lesson artifact](../CONTRIBUTING.md#opening-the-generated-notebooks). Downloading the notebook requires GitLab project access with the Developer role or higher. In Colab, uncomment the setup cell to install CUDA-Q and download the lesson files.

**Example — State Preparation** · [Markdown lesson](state-preparation/lesson.md) · [Jupyter notebook](https://gitlab-master.nvidia.com/cuda-q-academic/cuda-q-academic/-/jobs/artifacts/new-cuda-q-algorithm-lessons/file/lesson-artifacts/chemistry-simulations/state-preparation/lesson.html?job=test%3Anotebooks%3Amarkdown) · [Download .ipynb](https://gitlab-master.nvidia.com/cuda-q-academic/cuda-q-academic/-/jobs/artifacts/new-cuda-q-algorithm-lessons/raw/lesson-artifacts/chemistry-simulations/state-preparation/lesson.ipynb?job=build%3Anotebooks%3Amarkdown)
