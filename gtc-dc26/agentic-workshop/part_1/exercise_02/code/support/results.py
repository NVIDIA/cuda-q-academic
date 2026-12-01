"""Save measured outputs separately from the small learner-facing kernels."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]


def save_result(name, data):
    import cudaq

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = ROOT / "output" / f"{name}-{stamp}-{uuid.uuid4().hex[:6]}"
    folder.mkdir(parents=True)
    script = Path(sys.argv[0]).resolve()
    data = dict(data)
    data["provenance"] = {
        "script": script.name,
        "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        "cudaq_version": cudaq.__version__,
        "command": sys.argv,
        "utc": stamp,
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", "not restricted"),
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS", "runtime default"),
    }
    path = folder / "results.json"
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(data), flush=True)
    print(f"Saved: {path}", flush=True)
    return path
