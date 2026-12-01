"""Plot saved results, without interpretation or inferred timings."""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["backends", "noise", "retries", "mps"])
    parser.add_argument("results", type=Path, nargs="+")
    args = parser.parse_args()
    data = [json.loads(path.read_text()) for path in args.results]
    plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False})
    if args.kind == "backends":
        d = data[0]
        completed = [r for r in d["rows"] if r["status"] == "complete"]
        if any(not isinstance(r.get("process_seconds"), (int, float)) or
               not math.isfinite(r["process_seconds"]) or r["process_seconds"] <= 0 for r in completed):
            parser.error("Completed jobs must have recorded positive process_seconds; sampling times are not whole-job times.")
        fig, ax = plt.subplots(figsize=(11, 6))
        for target, marker, color in [("CPU", "o", "#526578"), ("GPU", "s", "#427F16")]:
            rows = [r for r in completed if r["target"] == target]
            ax.plot([r["qubits"] for r in rows], [r["process_seconds"] for r in rows],
                    marker=marker, color=color, label=target)
        failures = [f'{r["target"]} n={r["qubits"]}: {r["status"].replace("_", " ")}'
                    for r in d["rows"] if r["status"] not in ("complete", "not_run_cpu_limit", "not_run_after_cpu_failure")]
        cpu_limit = d["settings"].get("cpu_timeout", d["settings"]["timeout"])
        ax.axhline(cpu_limit, color="#9B5613", linestyle="--", label=f"CPU job limit: {cpu_limit:g} s")
        timeouts = [r for r in d["rows"] if r["target"] == "CPU" and r["status"] == "timeout"]
        if timeouts:
            ax.scatter([r["qubits"] for r in timeouts],
                       [r.get("timeout_seconds", cpu_limit) for r in timeouts],
                       marker="^", s=90, facecolors="white", edgecolors="#9B5613", zorder=5,
                       label="CPU timeout (deadline marker)")
        sizes = sorted({r["qubits"] for r in d["rows"]})
        if sizes:
            ax.set_xlim(min(sizes)-.5, max(sizes)+.5)
            ax.set_xticks(sizes if len(sizes) <= 16 else sorted({sizes[0], sizes[-1], *[n for n in sizes if n % 2 == 0]}))
        ax.set(xlabel="Qubits", ylabel="Whole-job wall time (seconds)",
               ylim=(0, 1.25*max([cpu_limit, *[r["process_seconds"] for r in completed]])))
        ax.legend(fontsize=10, loc="upper left", ncol=2); ax.grid(alpha=.2)
        circuit = completed[0].get("result", {}).get("circuit") if completed else None
        title = "Even-cycle max cut" if circuit == "maxcut_even_cycle" else "Historical circuit (see source)"
        fig.suptitle(f'{title} · FP64 · 1,000 shots per call · CPU: {d["settings"]["threads"]} threads / {d["gpu"]["name"]}', fontsize=14)
        fig.text(.02, .075, f'Whole job: startup + initialization + warmup + 3 calls + saving. GPU job guard: {d["settings"]["timeout"]:g} s.', fontsize=10)
        fig.text(.02, .045, "; ".join(failures) or "No failed trials recorded.", fontsize=9)
        fig.text(.02, .015, 'Curves show completed jobs only. Timeout markers show deadlines; failed or skipped jobs have no completed timing.', fontsize=9)
        fig.tight_layout(rect=[0, .12, 1, .94])
    elif args.kind == "noise":
        d = data[0]
        fig, ax = plt.subplots(figsize=(9, 5))
        states = [format(n, f'0{d["qubits"]}b') for n in range(2 ** d["qubits"])]
        x = np.arange(len(states))
        ax.bar(x - .2, [d["ideal_counts"].get(s, 0) for s in states], width=.4, label="Ideal", color="#526578")
        ax.bar(x + .2, [d["noisy_counts"].get(s, 0) for s in states], width=.4, label="Bit-flip noise" if d.get("noise_type") == "bit_flip" else "Depolarizing noise", color="#427F16")
        ax.set_xticks(x, states, rotation=45, ha="right")
        ax.set(xlabel="Measured bit string", ylabel="Shots", title=f'{"Even-cycle max cut" if d.get("circuit") == "maxcut_even_cycle" else "Historical circuit"} measurement counts · {d["shots"]:,} shots per condition')
        ax.legend(); fig.tight_layout()
    elif args.kind == "retries":
        d = data[0]
        fig, ax = plt.subplots(figsize=(9, 5))
        values = sorted((int(k), v) for k, v in d["retry_counts"].items())
        ax.bar([k for k, _ in values], [v for _, v in values], color="#427F16")
        ax.set(xlabel="Retries before success", ylabel="Shots", title=f'Returned retry counts · {d["shots"]:,} shots')
        fig.tight_layout()
    else:
        fields = ["qubits", "layers", "precision", "absolute_cutoff", "relative_cutoff", "reference_backend"]
        if any(any(d[field] != data[0][field] for field in fields) or
               d["provenance"]["script_sha256"] != data[0]["provenance"]["script_sha256"] for d in data):
            parser.error("MPS inputs must share circuit source, qubits, layers, precision, cutoffs and reference backend.")
        if len({d["bond_dimension"] for d in data}) != len(data):
            parser.error("Supply one recorded result for each bond dimension.")
        data.sort(key=lambda d: d["bond_dimension"])
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
        bonds = [d["bond_dimension"] for d in data]
        axes[0].plot(bonds, [d["percentage_error"] for d in data], "o-", color="#427F16")
        axes[0].set(xlabel="MPS bond dimension", ylabel="Relative observable error (%)", title="Error against state-vector reference")
        axes[1].plot(bonds, [d["mps_seconds"] for d in data], "s-", color="#526578")
        axes[1].set(xlabel="MPS bond dimension", ylabel="First observe call (seconds)", title="Runtime including compilation")
        for ax in axes:
            ax.set_xticks(bonds); ax.grid(alpha=.2)
        fig.tight_layout()
    path = args.results[0].parent / (args.kind + ".png")
    for extension in ("png", "svg", "pdf"):
        fig.savefig(path.with_suffix("." + extension), dpi=200)
    plt.close(fig)
    print(f"Plot: {path}")


if __name__ == "__main__":
    main()
