# Optional MQPU batch size study

This study extends section 6's independent-evaluation example by holding QAOA at 20 qubits and ten layers, then changing the number of evaluations and GPUs. In this configuration, each GPU provides one simulated QPU.

Use the [saved batch-size data](../review-data/plots/figures/p06_qaoa_batch_scaling.json) to compare one, two, and four GPUs. Inspect the time needed to complete each batch, then calculate speedup against the matching batch on one GPU. This analysis requires no GPU.

To try a smaller batch, use `parameters[:4]` in the loop in section 6. Keep the circuit and angles fixed when comparing GPU counts.

![QAOA batch time and speedup for increasing numbers of independent evaluations on one, two, and four GPU-backed QPUs.](../lesson-figures/p06_qaoa_batch_scaling.png)

One evaluation took about 0.021 seconds at every GPU count: the additional GPUs had no separate evaluations to process. For 256 evaluations, one GPU took 5.269 seconds and four took 1.314 seconds. A larger batch provides independent work for several GPUs. All configurations in this study use the MQPU API, including the one-GPU reference.

The measurements use FP64 exact expectations, one initialization/warm-up phase and three timed batches including result collection. Values are medians; timing whiskers show the minimum and maximum, rather than confidence intervals. The reference is the four-L4 host, October 29, 2026, CUDA-Q development revision `3c775df60263`.

Return to [section 6](../running-and-scaling-quantum-simulations.md).
