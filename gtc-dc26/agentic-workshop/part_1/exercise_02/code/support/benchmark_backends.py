"""Bounded CPU/GPU sweep; resume short chunks within the Coder command limit."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, help="Continue the printed results.json without rerunning completed trials.")
    parser.add_argument("--sizes", nargs="+", type=int,
                        default=list(range(4, 33, 2)))
    parser.add_argument("--cpu-timeout", type=float, default=10, help="CPU whole-process limit in seconds (at most 10).")
    parser.add_argument("--timeout", "--gpu-timeout", dest="timeout", type=float, default=60,
                        help="GPU whole-process limit in seconds (at most 60).")
    parser.add_argument("--budget", type=float, default=480)
    parser.add_argument("--cpu-max-qubits", type=int, default=27)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--gpu", type=int, default=0)
    args = parser.parse_args()
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
              for name in ["exercise_2a.py", "exercise_2b.py", "support/results.py", "support/benchmark_backends.py"]}
    if args.resume:
        path = args.resume.resolve()
        if not path.is_relative_to(ROOT / "output"):
            parser.error("Resume an output/results.json inside this exercise.")
        record = json.loads(path.read_text())
        if "cpu_timeout" not in record["settings"]:
            parser.error("This sweep predates the separate CPU timeout. Preserve it and start a new sweep.")
        if record["source_sha256"] != hashes:
            parser.error("Scripts changed since this sweep; do not combine different sources.")
        if record.get("active_trial"):
            parser.error("The last trial was interrupted; its evidence is retained. Do not silently retry it.")
        if record["state"] != "paused":
            print(f'Sweep state: {record["state"]}. Saved: {path}')
            return
        args = argparse.Namespace(**record["settings"])
        folder = path.parent
    else:
        if (not all(4 <= n <= 32 and n % 2 == 0 for n in args.sizes) or args.sizes != sorted(set(args.sizes))
                or not 0 < args.cpu_timeout <= 10 or not 0 < args.timeout <= 60 or not 0 < args.budget <= 600
                or not 2 <= args.cpu_max_qubits <= 27 or not 1 <= args.threads <= 8):
            parser.error("Use increasing even sizes 4–32; CPU timeout ≤10 s; GPU timeout ≤60 s; budget ≤600 s; CPU ≤27 qubits; 1–8 threads.")
        folder = ROOT / "output" / ("backends-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                                   + "-" + uuid.uuid4().hex[:6])
        folder.mkdir(parents=True)
        settings = vars(args).copy(); settings.pop("resume")
        cpu_model = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                          if line.startswith("model name")), "unavailable")
        record = {"settings": settings, "source_sha256": hashes,
                  "cpu": {"model": cpu_model, "allowed_cpus": sorted(os.sched_getaffinity(0))},
                  "precision": "fp64", "shots": 1000,
                  "seed": 42, "warmups": 1, "repeats": 3, "elapsed_seconds": 0,
                  "timing_metric": "whole_job_seconds",
                  "timing_scope": "worker process wall time; includes startup, initialization, warmup, three sample calls and result saving",
                  "state": "paused", "rows": []}
        path = folder / "results.json"

    # These short chunks leave room for plotting within the app's 120-second cap.
    chunk_start = time.monotonic()
    prior_elapsed = record["elapsed_seconds"]
    for attempt in range(3):
        check = subprocess.run(["nvidia-smi", f"--id={args.gpu}",
                                "--query-gpu=name,memory.total,memory.used,utilization.gpu",
                                "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True, timeout=5)
        gpu = [item.strip() for item in check.stdout.strip().split(",")]
        if len(gpu) == 4 and int(gpu[2]) <= 512 and int(gpu[3]) <= 10:
            break
        if attempt < 2:
            time.sleep(2)  # Utilization can briefly describe a just-finished worker.
    else:
        raise SystemExit("Selected GPU is busy; no new trials were started.")
    record.setdefault("gpu", {"name": gpu[0], "total_mib": int(gpu[1]), "used_mib_before": int(gpu[2])})
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(args.gpu), OMP_NUM_THREADS=str(args.threads),
               OPENBLAS_NUM_THREADS="1", CUDAQ_MAX_CPU_MEMORY_GB="0", MPLBACKEND="Agg")
    cpu_stopped = any(r["target"] == "CPU" and r["status"] in
                      ("failed", "timeout", "missing_result", "memory_limit", "allocation_failed") for r in record["rows"])
    trials = [(n, target, script) for n in args.sizes
              for target, script in [("CPU", "exercise_2a.py"), ("GPU", "exercise_2b.py")]]

    def save():
        record["elapsed_seconds"] = prior_elapsed + time.monotonic() - chunk_start
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, indent=2) + "\n")
        temporary.replace(path)

    def progress(message):
        with (folder / "progress.log").open("a") as stream:
            print(message, file=stream)
        print(message, flush=True)

    for n, target, script in trials[len(record["rows"]):]:
        trial_timeout = args.cpu_timeout if target == "CPU" else args.timeout
        skip_cpu = target == "CPU" and (cpu_stopped or n > args.cpu_max_qubits)
        used = time.monotonic() - chunk_start
        required = 0 if skip_cpu else trial_timeout
        if prior_elapsed + used + required > args.budget:
            record["state"] = "time_budget"
            break
        if used + required > 90:
            break  # Resume later; do not count a chunk boundary as a trial timeout.
        row = {"target": target, "qubits": n}
        if skip_cpu:
            row["status"] = "not_run_after_cpu_failure" if cpu_stopped else "not_run_cpu_limit"
        else:
            command = [sys.executable, str(ROOT / script), "--qubits", str(n)]
            row["command"] = command
            row["timeout_seconds"] = trial_timeout
            log = folder / f"{target.lower()}-{n}.log"
            row["log"] = str(log.relative_to(ROOT))
            record["active_trial"] = row
            save()
            progress(f"{target} {n} qubits: running")
            start = time.monotonic()
            # Inherit the app command's process group: Stop must reach the worker.
            # Save output directly, so even an interrupted trial keeps its evidence.
            with log.open("w") as stream:
                proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
                try:
                    proc.wait(timeout=trial_timeout)
                    row["status"] = "complete" if proc.returncode == 0 else "failed"
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
                    row["status"] = "timeout"
            row["process_seconds"] = time.monotonic() - start
            row["exit_code"] = proc.returncode
            output = log.read_text()
            if row["status"] == "complete":
                lines = [line for line in output.splitlines() if line.startswith('{"backend":')]
                if not lines:
                    row["status"] = "missing_result"
                else:
                    row["result"] = json.loads(lines[-1])
                    row["median_seconds"] = row["result"]["median_seconds"]
                    row["whole_job_seconds"] = row["process_seconds"]
            elif row["status"] == "failed" and "State vector exceeds configured GPU and CPU memory" in output:
                row["status"] = "memory_limit"
            elif row["status"] == "failed" and re.search(
                    r"out.of.memory|failed to allocate|insufficient.*memory|cudaErrorMemoryAllocation", output, re.I):
                row["status"] = "allocation_failed"
            if row["status"] != "complete":
                if target == "CPU":
                    cpu_stopped = True
                else:
                    record["state"] = "gpu_failed"
            record.pop("active_trial", None)
        record["rows"].append(row)
        save()
        progress(f'{target} {n} qubits: {row["status"]}' +
              (f' {row["whole_job_seconds"]:.6f} s whole job' if "whole_job_seconds" in row else ""))
        if record["state"] == "gpu_failed":
            break
    if len(record["rows"]) == len(trials):
        record["state"] = "complete" if record["state"] == "paused" else record["state"]
    save()
    with (folder / "timings.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["target", "qubits", "status", "whole_job_seconds",
                                                   "process_seconds", "timeout_seconds"], extrasaction="ignore")
        writer.writeheader(); writer.writerows(record["rows"])
    subprocess.run([sys.executable, str(ROOT / "support/plot_results.py"),
                    "backends", str(path)], cwd=ROOT, env=env, check=True, timeout=15)
    progress(f'Sweep state: {record["state"]}. Saved: {path}')
    if record["state"] == "paused":
        print(f'Continue: python3 support/benchmark_backends.py --resume {path}', flush=True)


if __name__ == "__main__":
    main()
