# Chemistry Simulations
This collection of notebooks explores techniques for calculating molecular ground state energies, a fundamental problem in the field. The notebooks offer a deep dive into implementing several approaches including ADAPT-VQE, Krylov subspace methods, QPE, and QM/MM. The notebooks can be completed in any order, though there are a couple of exercises that assume you are completing them in the suggested order. Learners who need an introduction to VQE should first complete [Quick Start to Quantum lesson 04](../quick-start-to-quantum/04_quick_start_to_quantum.ipynb).

*Pre-requisites:* Learners should have familiarity with Jupyter notebooks and programming in Python and CUDA-Q. Since these notebooks cover chemistry and materials science simulations, domain knowledge is helpful. It is assumed the reader has some familiarity already with quantum computation and is comfortable with braket notation and the concepts of qubits, quantum circuits, measurement, and circuit sampling. The CUDA-Q Academic course entitled "Quick Start to Quantum Computing with CUDA-Q" provide a walkthrough of this prerequisite CUDA-Q knowledge if the reader is new to quantum computing and CUDA-Q or needs refreshing.

## Notebooks
The Jupyter notebooks in this folder are designed to run on GPUs in an environment with CUDA-Q and Python.  For instructions on how to install CUDA-Q on your machine, check out this [guide](https://nvidia.github.io/cuda-quantum/latest/using/quick_start.html#install-cuda-q).

Otherwise, explore our [Learning Pathways page](https://nvidia.github.io/cuda-q-academic/learningpath.html) for additional cloud-based options to run these notebooks.

## Agentic CUDA-Q Academic lessons

Read the Markdown or open the generated Jupyter notebook. Run the provided CUDA-Q scripts, interpret the results, and use a coding agent for the final open-ended project.

In Colab, uncomment the setup block to install CUDA-Q and load the files from the [lesson artifact ZIP](../CONTRIBUTING.md#opening-the-generated-notebooks).

- [State Preparation](state-preparation/lesson.md)
- [Double Factorization](double-factorization/lesson.md)
