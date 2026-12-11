#!/usr/bin/env python3
"""Execute the standalone CUDA-Q examples in widget-examples/.

check_examples.py is the fast static gate (parse, manifest, snippet). This is
the behavioural one: it actually runs each example against CUDA-Q so that a
renamed or removed CUDA-Q API fails CI instead of shipping to learners. Nothing
here is GPU-bound -- no example calls set_target, so all of them run on the
default qpp-cpu simulator, and none uses more than 8 qubits.

Examples declare their dependencies in a leading `# pip install ...` comment.
Those declarations are grouped into the environments below. An example whose
declared packages are not covered by exactly one environment is an error, so
adding a new dependency forces a deliberate update here rather than silently
running against the wrong environment.

Usage:
  run_examples.py --list                 # environment names, for the CI matrix
  run_examples.py --requirements NAME    # pip args for that environment
  run_examples.py --group NAME           # run that environment's examples
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = "widget-examples"
MANIFEST = f"{EXAMPLES_DIR}/manifest.json"

# The chemistry examples pin CUDA-Q 0.15.1 and must not be merged into the
# general environment (their own pip lines pin it). The unpinned groups are compatible with
# each other, so they share one environment to avoid repeating a large install.
ENVIRONMENTS = {
    "general": ["cudaq", "qutip", "matplotlib", "scipy"],
    "algorithms": ["cudaq-algorithms", "pyscf"],
    "qec": ["cudaq-qec"],
    "chemistry": ["cudaq==0.15.1", "cudaq-algorithms==0.1.0", "pyscf"],
}


def declared_packages(source: str) -> list[str]:
    first = source.splitlines()[0].strip() if source.strip() else ""
    prefix = "# pip install "
    if not first.startswith(prefix):
        return []
    return first[len(prefix):].split()


def environment_for(packages: list[str]) -> str | None:
    matches = [name for name, allowed in ENVIRONMENTS.items() if set(packages) <= set(allowed)]
    return matches[0] if len(matches) == 1 else None


def group_examples(manifest: dict, read: callable) -> tuple[dict[str, list[str]], list[str]]:
    """Map environment name -> example paths, plus any assignment errors."""
    groups: dict[str, list[str]] = {name: [] for name in ENVIRONMENTS}
    errors: list[str] = []
    for entry in manifest.get("examples", []):
        path = entry.get("python")
        source = read(path) if path else None
        if source is None:
            errors.append(f"{path}: does not exist")
            continue
        packages = declared_packages(source)
        if not packages:
            errors.append(f"{path}: missing a leading '# pip install ...' comment")
            continue
        name = environment_for(packages)
        if name is None:
            errors.append(
                f"{path}: dependencies {' '.join(packages)} are not covered by exactly one "
                f"environment; update ENVIRONMENTS in ci/widgets/run_examples.py"
            )
            continue
        groups[name].append(path)
    return groups, errors


def run_example(path: str, root: Path, timeout: int) -> str | None:
    """Run one example; return an error description or None on success."""
    try:
        completed = subprocess.run(
            [sys.executable, path],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout,
            # Agg keeps matplotlib headless; examples must not need a display.
            env={**os.environ, "MPLBACKEND": "Agg"},
        )
    except subprocess.TimeoutExpired:
        return f"{path}: timed out after {timeout}s"
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        tail = "\n      ".join(detail[-12:]) or "no output"
        return f"{path}: exited {completed.returncode}\n      {tail}"
    return None


def write_summary(root: Path, group: str, total: int, failures: list[str]) -> None:
    """Record the outcome for the Slack notifier (ci/widgets/notify-slack.mjs).

    Written next to the Playwright report so one artifact path covers both, and
    written on success as well as failure so a scheduled run can tell "all
    examples passed" apart from "the job never got this far".
    """
    directory = root / "test-results"
    directory.mkdir(parents=True, exist_ok=True)
    lines = [f"group={group}", f"total={total}", f"failed={len(failures)}"]
    # Only the first line of each failure; the job log has the full traceback.
    lines += [failure.splitlines()[0] for failure in failures]
    (directory / f"examples-{group}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--group", help="environment whose examples to run")
    parser.add_argument("--requirements", help="print pip args for an environment")
    parser.add_argument("--list", action="store_true", help="print environment names")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--skip-missing", action="store_true", help="succeed when widget-examples/ is absent")
    args = parser.parse_args(argv)

    if args.list:
        print("\n".join(ENVIRONMENTS))
        return 0
    if args.requirements:
        if args.requirements not in ENVIRONMENTS:
            print(f"ERROR: unknown environment {args.requirements}.", file=sys.stderr)
            return 2
        print(" ".join(ENVIRONMENTS[args.requirements]))
        return 0

    root = Path(args.root).resolve()
    if not (root / EXAMPLES_DIR).is_dir():
        if args.skip_missing:
            print(f"{EXAMPLES_DIR}/ is not present on this branch; nothing to run.")
            return 0
        print(f"ERROR: {EXAMPLES_DIR}/ does not exist.", file=sys.stderr)
        return 1

    def read(path: str) -> str | None:
        target = root / path
        return target.read_text(encoding="utf-8") if target.is_file() else None

    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    groups, errors = group_examples(manifest, read)
    if errors:
        print(f"{len(errors)} problem(s) grouping examples:\n", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    if args.group not in ENVIRONMENTS:
        print(f"ERROR: --group must be one of {', '.join(ENVIRONMENTS)}.", file=sys.stderr)
        return 2

    paths = groups[args.group]
    if not paths:
        print(f"No examples use the {args.group} environment.")
        return 0

    failures = [error for error in (run_example(path, root, args.timeout) for path in paths) if error]
    write_summary(root, args.group, len(paths), failures)
    for failure in failures:
        print(f"  - {failure}", file=sys.stderr)
    if failures:
        print(f"\n{len(failures)} of {len(paths)} {args.group} example(s) failed.", file=sys.stderr)
        return 1
    print(f"{len(paths)} {args.group} example(s) ran successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
