#!/usr/bin/env python3
"""Static checks for the standalone CUDA-Q examples in `widget-examples/`.

The examples are the code students copy out of a widget page and paste into a
notebook. Nothing on this branch executes them: there is no CUDA-Q runtime and
no GPU here, and the three chemistry examples need a pinned environment that
conflicts with the other nineteen. These checks therefore cover the failures
that are both silent and cheap to detect:

  syntax    every example parses as Python, so a broken file is caught before
            a student pastes it into a cell.
  manifest  every manifest entry points at files that exist, every example is
            listed exactly once, and widget IDs are unique.
  drift     the code displayed in the widget page is byte-for-byte the code in
            the .py file. The HTML copy is syntax-highlighted by hand, so the
            two can silently diverge; this is the check that keeps "the code we
            tested" and "the code students get" the same thing.

Stdlib only, so the job needs no package installation.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = "widget-examples"
MANIFEST = f"{EXAMPLES_DIR}/manifest.json"
SCHEMA_VERSION = 1

# The displayed block is the .py source with its leading `# pip install ...`
# comment rewritten as a `%pip install ...` magic so the snippet is directly
# runnable in a notebook cell. Nothing else may differ.
PIP_COMMENT = re.compile(r"^# pip install ")
SNIPPET = re.compile(r'<code class="snippet-code">(.*?)</code>', re.DOTALL)
TAG = re.compile(r"<[^>]+>")


def notebook_ready(source: str) -> str:
    """Apply the one permitted source -> displayed-snippet transformation."""
    return PIP_COMMENT.sub("%pip install ", source, count=1)


def displayed_snippet(document: str) -> str | None:
    """Extract the copyable code from a widget page, undoing highlighting."""
    match = SNIPPET.search(document)
    if match is None:
        return None
    return unescape(TAG.sub("", match.group(1)))


def check_manifest(manifest: dict, read: callable) -> list[str]:
    """Validate manifest shape and that every referenced file exists."""
    errors = []
    version = manifest.get("schema_version")
    if version != SCHEMA_VERSION:
        errors.append(f"{MANIFEST}: expected schema_version {SCHEMA_VERSION}, found {version!r}")

    entries = manifest.get("examples")
    if not isinstance(entries, list) or not entries:
        errors.append(f"{MANIFEST}: 'examples' must be a non-empty list")
        return errors

    seen_ids, seen_python = set(), set()
    for index, entry in enumerate(entries):
        where = f"{MANIFEST}[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: entry must be an object")
            continue

        missing = [key for key in ("widget_id", "html", "python") if not entry.get(key)]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
            continue

        widget_id, html_path, python_path = entry["widget_id"], entry["html"], entry["python"]
        if widget_id in seen_ids:
            errors.append(f"{where}: duplicate widget_id {widget_id!r}")
        seen_ids.add(widget_id)

        if python_path in seen_python:
            errors.append(f"{where}: {python_path} is referenced by more than one entry")
        seen_python.add(python_path)

        if not python_path.startswith(f"{EXAMPLES_DIR}/") or not python_path.endswith(".py"):
            errors.append(f"{where}: python must be a .py file under {EXAMPLES_DIR}/, found {python_path!r}")
        if not html_path.endswith(".html"):
            errors.append(f"{where}: html must be a .html file, found {html_path!r}")

        for path in (python_path, html_path):
            if read(path) is None:
                errors.append(f"{where}: {path} does not exist")
    return errors


def check_examples(manifest: dict, read: callable, listing: list[str]) -> list[str]:
    """Parse each example and compare it against the snippet in its page."""
    errors = []
    listed = set()

    for entry in manifest.get("examples", []):
        if not isinstance(entry, dict):
            continue
        python_path, html_path = entry.get("python"), entry.get("html")
        widget_id = entry.get("widget_id")
        if not (python_path and html_path):
            continue
        listed.add(python_path)

        source = read(python_path)
        if source is None:
            continue  # already reported by check_manifest

        try:
            ast.parse(source, filename=python_path)
        except SyntaxError as error:
            errors.append(f"{python_path}: line {error.lineno}: {error.msg}")
            continue  # a file that does not parse cannot be compared usefully

        if not PIP_COMMENT.match(source):
            errors.append(
                f"{python_path}: must start with a '# pip install ...' comment so the "
                f"displayed snippet can install its dependencies"
            )

        document = read(html_path)
        if document is None:
            continue  # already reported by check_manifest

        shown = displayed_snippet(document)
        if shown is None:
            errors.append(f"{html_path}: no <code class=\"snippet-code\"> block for {widget_id}")
            continue

        expected = notebook_ready(source)
        if shown.strip("\n") != expected.strip("\n"):
            errors.append(
                f"{html_path}: displayed code for {widget_id} does not match {python_path}.\n"
                + indent(diff(expected, shown, python_path, html_path))
            )

    for path in sorted(set(listing) - listed):
        errors.append(f"{path}: present in {EXAMPLES_DIR}/ but not listed in {MANIFEST}")
    return errors


def diff(expected: str, actual: str, expected_name: str, actual_name: str) -> str:
    import difflib

    lines = difflib.unified_diff(
        expected.splitlines(), actual.splitlines(), expected_name, actual_name, lineterm="", n=1
    )
    return "\n".join(list(lines)[:20])


def indent(text: str) -> str:
    return "".join(f"    {line}\n" for line in text.splitlines()).rstrip("\n")


def run(root: Path) -> list[str]:
    def read(path: str) -> str | None:
        target = root / path
        return target.read_text(encoding="utf-8") if target.is_file() else None

    raw = read(MANIFEST)
    if raw is None:
        return [f"{MANIFEST} does not exist"]
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as error:
        return [f"{MANIFEST}: invalid JSON: {error}"]

    listing = [
        f"{EXAMPLES_DIR}/{path.name}" for path in sorted((root / EXAMPLES_DIR).glob("*.py"))
    ]
    return check_manifest(manifest, read) + check_examples(manifest, read, listing)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="repository checkout to check")
    parser.add_argument(
        "--skip-missing",
        action="store_true",
        help=f"exit 0 when {EXAMPLES_DIR}/ is absent, for branches that predate it",
    )
    args = parser.parse_args(argv)

    if not (args.root / EXAMPLES_DIR).is_dir():
        if args.skip_missing:
            print(f"{EXAMPLES_DIR}/ is not present on this branch; nothing to check.")
            return 0
        print(f"ERROR: {EXAMPLES_DIR}/ does not exist.", file=sys.stderr)
        return 1

    errors = run(args.root)
    if errors:
        print(f"{len(errors)} problem(s) found in {EXAMPLES_DIR}/:\n", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    count = len(list((args.root / EXAMPLES_DIR).glob("*.py")))
    print(f"{count} example(s) parse, are listed in the manifest, and match their widget pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
