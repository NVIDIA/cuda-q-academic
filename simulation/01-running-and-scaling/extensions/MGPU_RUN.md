# Optional: run GHZ across GPUs

Use these commands from the lesson folder in a prepared CUDA-Q/MPI environment. Run the first command for one GPU or choose the command that matches your GPU count.

MPI (Message Passing Interface) coordinates processes, called ranks. This example uses one rank per GPU. The distributed run sets `CUDAQ_MGPU_NQUBITS_THRESH=10` before CUDA-Q is imported so that the small 12-qubit state is distributed.

```bash
CUDA_VISIBLE_DEVICES=0 python3 scripts/mgpu.py
CUDA_VISIBLE_DEVICES=0,1 CUDAQ_MGPU_NQUBITS_THRESH=10 mpiexec -np 2 python3 scripts/mgpu.py --mgpu
CUDA_VISIBLE_DEVICES=0,1,2,3 CUDAQ_MGPU_NQUBITS_THRESH=10 mpiexec -np 4 python3 scripts/mgpu.py --mgpu
```

All three runs use the same 12-qubit GHZ kernel, FP64 precision, and 10,000 samples. The script prints the counts once. Check that the counts sum to 10,000 and contain only all-zero and all-one bitstrings, with approximately equal counts. The individual counts can differ between runs.

This small run demonstrates selecting distributed simulation; it is not a capacity limit. Use the supplied capacity measurements for the memory investigation. There is no need to exhaust memory on your own runtime.

Inspect the [example script](../scripts/mgpu.py), or return to [section 5](../running-and-scaling-quantum-simulations.md).
