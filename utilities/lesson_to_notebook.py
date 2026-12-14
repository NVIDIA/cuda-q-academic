"""Build and execute the Jupyter editions of catalogued Markdown lessons."""

import argparse
import base64
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_LINK = re.compile(r"^\[Exercise script\]\((scripts/[^)]+\.py)\)$", re.MULTILINE)
SCRIPT_CALL = re.compile(r"""run_script\((["'])(scripts/[^"']+\.py)\1\)""")
ALERT = re.compile(r"^> \[!TIP\]\n((?:^>[^\n]*(?:\n|$))+)", re.MULTILINE)
GREEN_BOX = ('<div class="exercise" style="background-color: #d9efc0; border-left: 6px solid '
             '#76b900; border-radius: 6px; color: #1a1a1a; margin: 1.5rem 0; padding: 1rem 1.2rem;">')


def require_file(folder, name, location):
    path = (folder / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError(f"{location}: missing or out-of-folder file {name!r}")
    return path


def notebook_prose(text, folder):
    """Resolve lesson-relative links from the module-level notebook."""
    links = r"""(?P<prefix>\]\(|href=["'])(?P<path>(?:[\w.-]+/)*[\w.-]+\.(?:md|py|ipynb))(?P<fragment>#[\w.-]+)?(?=[)"'])"""

    def module_link(match):
        target = match["path"]
        resolved = (folder / target).resolve()
        if not resolved.is_relative_to(ROOT) or not resolved.is_file():
            raise ValueError(f"{folder}: missing linked file {target}")
        return match["prefix"] + os.path.relpath(resolved, folder.parent) + (match["fragment"] or "")

    return re.sub(links, module_link, text)


def notebook_markdown(text, folder):
    """Embed local figures for Colab and render GitHub green alerts in Jupyter."""
    def embed(match):
        name = match["path"]
        if "://" in name or name.startswith("data:"):
            return match[0]
        image = require_file(folder, name, folder)
        mime = mimetypes.guess_type(image.name)[0]
        if not mime or not mime.startswith("image/"):
            raise ValueError(f"{image}: expected a lesson figure")
        data = base64.b64encode(image.read_bytes()).decode("ascii")
        return match["prefix"] + f"data:{mime};base64,{data}"

    def green_box(match):
        lines = [re.sub(r"^> ?", "", line) for line in match[1].splitlines()]
        return GREEN_BOX + "\n\n" + "\n".join(lines) + "\n\n</div>\n"

    text = notebook_prose(text, folder)
    text = ALERT.sub(green_box, text)
    figures = r"""(?P<prefix>!\[[^\n]*?\]\(|<img\b[^>]*?\bsrc=["'])(?P<path>[^\s)"']+)"""
    return re.sub(figures, embed, text, flags=re.IGNORECASE)


def read_lesson(path):
    import jupytext

    # Restore the hidden license fence as the first notebook code cell.
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"^<!--\n(```python\n# SPDX-License-Identifier:[^\n]*\n.*?)^(```)\n-->$",
                    r"\1\2", source, count=1, flags=re.MULTILINE | re.DOTALL)
    return jupytext.reads(source, fmt="md")


def build(path):
    import nbformat

    notebook = read_lesson(path)
    links = []
    calls = []
    for index, cell in enumerate(notebook.cells):
        if cell.cell_type == "markdown":
            links.extend(SCRIPT_LINK.findall(cell.source))
            cell.source = notebook_markdown(cell.source, path.parent)
        elif cell.source.startswith("run_script("):
            match = SCRIPT_CALL.fullmatch(cell.source)
            if not match:
                raise ValueError(f"{path}: expected a single exercise script call")
            name = match[2]
            require_file(path.parent / "scripts", name.removeprefix("scripts/"), path)
            calls.append(name)
        cell.id = hashlib.sha256(f"{index}:{cell.source}".encode()).hexdigest()[:12]
    if links != calls:
        raise ValueError(f"{path}: exercise links and run_script cells must match in order")
    if (len(notebook.cells) < 2
            or notebook.cells[0].cell_type != "code"
            or "SPDX-License-Identifier:" not in notebook.cells[0].source
            or notebook.cells[1].cell_type != "markdown"
            or not notebook.cells[1].source.startswith("# ")):
        raise ValueError(f"{path}: expected a license cell followed by the lesson title")
    nbformat.validate(notebook)
    return notebook


def test_scripts(lesson_folder):
    """Run each linked exercise once, independently of the notebook kernel."""
    scripts = SCRIPT_LINK.findall((lesson_folder / "lesson.md").read_text(encoding="utf-8"))
    failed = []
    for name in dict.fromkeys(scripts):
        script = require_file(lesson_folder / "scripts", name.removeprefix("scripts/"), lesson_folder)
        print(f"Running {script}", flush=True)
        result = subprocess.run([sys.executable, "-u", str(script)], cwd=lesson_folder)
        if result.returncode:
            failed.append(name)
    if failed:
        raise RuntimeError("Failed scripts: " + ", ".join(failed))


def build_lesson(path, destination):
    import nbformat

    notebook = build(path)
    # Only replace a directory this tool populated on a previous build.
    public_name = destination.name + ".ipynb"
    existing_build = ((destination / "lesson.ipynb").is_file()
                      or ((destination / "lesson.md").is_file()
                          and (destination.parent / public_name).is_file()))
    if destination.exists() and not existing_build:
        raise ValueError(f"Choose an empty output location; {destination} already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp) / "new"
        shutil.copytree(path.parent, work, ignore=shutil.ignore_patterns(
            "lesson*.ipynb", "__pycache__", ".ipynb_checkpoints"))
        clean = Path(temp) / public_name
        nbformat.write(notebook, clean)
        previous = Path(temp) / "previous"
        if destination.exists():
            destination.rename(previous)
        try:
            work.rename(destination)
            clean.replace(destination.parent / clean.name)
        except OSError:
            if destination.exists() and not work.exists():
                destination.rename(work)
            if previous.exists():
                previous.rename(destination)
            raise


def execute(path, kernel):
    import nbformat
    from nbclient import NotebookClient

    notebook = nbformat.read(path, as_version=4)
    nbformat.validate(notebook)
    try:
        client = NotebookClient(notebook, kernel_name=kernel, timeout=1800)
        client.execute(cwd=str(path.parent), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    finally:
        nbformat.write(notebook, path.with_suffix(".executed.ipynb"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lessons", nargs="*", type=Path, help="lesson.md paths (default: all catalogued Markdown lessons)")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "lesson-artifacts",
                        help="dedicated output tree for generated lesson folders")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="build all selected notebooks, then execute them")
    mode.add_argument("--execute-built", action="store_true", help="execute the existing build artifacts")
    mode.add_argument("--test-scripts", action="store_true", help="run the exercise scripts from existing build artifacts")
    parser.add_argument("--kernel", default="python3", help="Jupyter kernel for execution")
    args = parser.parse_args()
    lessons = args.lessons
    if not lessons:
        catalog = json.loads((ROOT / "curriculum.json").read_text())
        lessons = [ROOT / item["repo_path"] for item in catalog["lessons"].values()
                   if item["source_kind"] == "local_markdown"]
    notebooks = []
    for path in lessons:
        path = path.resolve()
        relative = path.relative_to(ROOT)
        destination = (args.output_dir / relative.parent).resolve()
        if destination.is_relative_to(path.parent) or path.parent.is_relative_to(destination):
            parser.error(f"Output overlaps lesson sources: {destination}")
        notebook = destination.parent / (destination.name + ".ipynb")
        if not (args.execute_built or args.test_scripts):
            print(f"Building {relative} -> {notebook}", flush=True)
            build_lesson(path, destination)
        notebooks.append(notebook)

    if args.execute or args.execute_built or args.test_scripts:
        failed = []
        for notebook in notebooks:
            try:
                if args.test_scripts:
                    test_scripts(notebook.with_suffix(""))
                else:
                    print(f"Executing {notebook}", flush=True)
                    execute(notebook, args.kernel)
            except Exception:
                traceback.print_exc()
                failed.append(str(notebook))
            else:
                print(f"Passed {notebook.with_suffix('') if args.test_scripts else notebook}", flush=True)
        if failed:
            label = "script bundles" if args.test_scripts else "notebooks"
            sys.exit(f"Failed {label}:\n" + "\n".join(failed))


if __name__ == "__main__":
    main()
