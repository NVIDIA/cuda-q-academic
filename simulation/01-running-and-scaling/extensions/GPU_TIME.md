# Completion time and allocated GPU-hours

Optional extension to the CPU/GPU/scaling workbook. Run from the lesson folder with the supplied data; no GPU is required.

The fastest configuration need not use the fewest GPU-hours. For a fixed number of allocated GPUs, multiply elapsed seconds by the GPU count and divide by 3,600. This counts allocated GPU time over the measured interval; it is not a utilization measurement or a provider's complete bill.

Use the saved 24-qubit, 20-evaluation results from the matched batch experiment. This cell reads supplied data and requires no GPU.

```python
import json
from pathlib import Path

REFERENCE = Path("review-data")
records = json.loads(
    (REFERENCE / "plots/figures/p05_qaoa_execution_modes.json").read_text()
)["points"]

selected = [
    row for row in records
    if row["status"] == "ok" and row["qubits"] == 24
    and row["jobs"] == 20
    and (row["target"], row["gpus"]) in {
        ("gpu", 1), ("mgpu", 4), ("mqpu", 4)
    }
]
for row in selected:
    seconds = row["median_s"]
    gpu_hours = row["gpus"] * seconds / 3_600
    print(f"{row['target']:5s}: {seconds:.3f} s, {gpu_hours:.6f} GPU-hours")
```

| Configuration | Batch time (s) | GPUs | GPU-hours during the timed batch |
|---|---:|---:|---:|
| One GPU | 11.051 | 1 | 0.003070 |
| MGPU | 5.350 | 4 | 0.005944 |
| MQPU | 2.781 | 4 | 0.003090 |

Four-GPU MGPU completes the batch sooner than one GPU, while using more allocated GPU time over this interval. MQPU completes it sooner again, using approximately the same GPU time as the one-GPU run. These measurements exclude process startup, warm-up, and idle time outside the batch; they are evidence for this calculation rather than a prediction of a complete application's cost.

