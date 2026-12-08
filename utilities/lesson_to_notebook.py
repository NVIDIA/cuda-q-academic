"""Build and execute the Jupyter editions of catalogued Markdown lessons."""

import argparse
import base64
import hashlib
from html.parser import HTMLParser
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import traceback
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(r"<!--\s*notebook:\s*(prose|figure|code)(?:\s+([^\s]+))?\s*-->")
IMAGE = re.compile(r"!\[[^\n]*\]\(([^\s)]+)\)")
SCRIPT_LINK = re.compile(r"\[Exercise script\]\(([^)]+)\)")
FENCE = re.compile(r"^(?: {0,3}> ?)* {0,3}(`{3,}|~{3,})(.*)$")


def lesson_blocks(path):
    """Return the marked blocks, leaving examples of markup inside fences alone."""
    marker = None
    lines = []
    delimiter = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        fence = FENCE.match(line)
        if delimiter:
            if fence and fence[1].startswith(delimiter) and not fence[2].strip():
                delimiter = None
        elif fence:
            delimiter = fence[1]
        elif re.match(r"^\s*<!--\s*notebook\b", line):
            match = MARKER.fullmatch(line.strip())
            if not match or (match[1] == "code") != bool(match[2]):
                raise ValueError(f"{path}:{number}: invalid notebook marker: {line}")
            if marker:
                yield (*marker, "\n".join(lines).strip("\n"))
            elif any(text.strip() for text in lines):
                raise ValueError(f"{path}: content before the first notebook marker")
            marker = (match[1], match[2], number)
            lines = []
            continue
        elif marker and marker[0] == "prose":
            visible = line.strip().removeprefix("> ").strip()
            if SCRIPT_LINK.fullmatch(visible) or IMAGE.fullmatch(visible) or visible.startswith("<img "):
                raise ValueError(f"{path}:{number}: add a notebook code or figure marker before this component")
        lines.append(line)
    if delimiter:
        raise ValueError(f"{path}: unclosed code fence")
    if not marker:
        raise ValueError(f"{path}: missing notebook markers")
    yield (*marker, "\n".join(lines).strip("\n"))


class ImageTag(HTMLParser):
    """Read the src attribute of a standalone HTML image."""
    src = None

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.src = dict(attrs).get("src")


def require_file(folder, name, location):
    path = (folder / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError(f"{location}: missing or out-of-folder file {name!r}")
    return path


def notebook_prose(text, folder):
    """Validate links that readers can open from the extracted artifact."""
    links = r"""(?P<prefix>\]\(|href=["'])(?P<path>(?:[\w.-]+/)*[\w.-]+\.(?:md|py|ipynb))(?P<fragment>#[\w.-]+)?(?=[)"'])"""
    for match in re.finditer(links, text):
        target = match["path"]
        resolved = (folder / target).resolve()
        if not resolved.is_relative_to(ROOT) or not resolved.is_file():
            raise ValueError(f"{folder}: missing linked file {target}")
    return text


def lesson_cells(path):
    for kind, name, line, body in lesson_blocks(path):
        location = f"{path}:{line}"
        if kind == "code":
            if not name.startswith("scripts/") or Path(name).suffix != ".py":
                raise ValueError(f"{location}: expected a lesson-relative scripts/*.py path")
            require_file(path.parent / "scripts", name[len("scripts/"):], location)
            if body:
                link = SCRIPT_LINK.fullmatch(body.strip())
                if not link or link[1] != name:
                    raise ValueError(f"{location}: expected the matching exercise link or the next marker")
            yield "markdown", f"View the full script: [`{name}`]({quote(name)})."
            yield "code", f"run_script({json.dumps(name)})"
        elif kind == "figure":
            image = body.strip().removeprefix("> ").strip()
            match = IMAGE.fullmatch(image)
            src = match[1] if match else None
            if not src and re.fullmatch(r"<img\b[^>]*>", image, re.IGNORECASE):
                tag = ImageTag()
                tag.feed(image)
                src = tag.src
            if not src:
                raise ValueError(f"{location}: expected a single local Markdown image or HTML img")
            asset = require_file(path.parent, src, location)
            # Colab renders Markdown outside the kernel. Embed the exact branch figure.
            mime_type = mimetypes.guess_type(asset.name)[0]
            if not mime_type or not mime_type.startswith("image/"):
                raise ValueError(f"{location}: unknown image format {src!r}")
            data = base64.b64encode(asset.read_bytes()).decode("ascii")
            url = f"data:{mime_type};base64,{data}"
            if match:
                body = body.replace(f"]({src})", f"]({url})")
            else:
                body = re.sub(r"""(\bsrc\s*=\s*["'])""" + re.escape(src) + r"""(["'])""",
                              lambda m: m[1] + url + m[2], body, flags=re.IGNORECASE)
            yield "markdown", body
        else:
            if not body.strip():
                raise ValueError(f"{location}: empty prose block")
            yield "markdown", notebook_prose(body, path.parent)


def build(path):
    template = json.loads((ROOT / "notebook_template.ipynb").read_text())
    content = iter(lesson_cells(path))
    first_kind, intro = next(content)
    if first_kind != "markdown" or not intro.startswith("# "):
        raise ValueError(f"{path}: the first prose block must begin with the lesson title")
    folder = path.parent.relative_to(ROOT)
    packages = "cudaq cudaq-algorithms numpy"
    if folder.parts[0] == "chemistry-simulations":
        packages += " pyscf"
    entries = [
        ("code", "".join(template["cells"][0]["source"])),
        ("markdown", intro),
        ("code", "## In Colab, select a GPU runtime and uncomment the lines below.\n"
         "## This downloads the lesson files from CUDA-Q Academic on GitHub.\n"
         "## In a local Jupyter or Brev lesson folder, skip this cell.\n"
         f"# %pip install {packages}\n"
         "# from urllib.request import urlretrieve\n"
         "# from zipfile import ZipFile\n"
         "# archive, _ = urlretrieve('https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip')\n"
         f"# folder = 'cuda-q-academic-main/{folder.as_posix()}/'\n"
         "# with ZipFile(archive) as repo:\n"
         "#     if folder + 'lesson.md' not in repo.namelist():\n"
         "#         raise FileNotFoundError(f'{folder} is missing from the public main branch.')\n"
         "#     repo.extractall('/content', [name for name in repo.namelist() if name.startswith(folder)])"),
        ("markdown", "After running the Colab setup, restart the session and continue with the next cell. "
         "You can explore the downloaded lesson in Colab’s Files panel."),
        ("code", "from pathlib import Path\nimport os\nimport subprocess\nimport sys\n\n"
         "# In Colab, run the examples from the downloaded lesson folder.\n"
         f"colab_lesson = Path('/content/cuda-q-academic-main/{folder.as_posix()}')\n"
         "if Path.cwd().is_relative_to('/content') and colab_lesson.is_dir():\n"
         "    os.chdir(colab_lesson)\n"
         "if not Path('scripts').is_dir():\n"
         "    raise FileNotFoundError('Run the Colab setup above, or open the notebook in its lesson folder.')\n\n"
         "def run_script(path):\n"
         "    \"\"\"Show the script's output in this cell and raise if the exercise fails.\"\"\"\n"
         "    command = [sys.executable, '-u', path]\n"
         "    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:\n"
         "        for line in process.stdout:\n"
         "            print(line, end='', flush=True)\n"
         "        if process.wait() != 0:\n"
         "            raise subprocess.CalledProcessError(process.returncode, command)"),
    ]
    section = 0
    for kind, source in content:
        if kind == "markdown" and source.startswith("## "):
            section += 1
            source = f"---\n\n## {section}. {source[3:]}"
        entries.append((kind, source))

    cells = []
    for kind, source in entries:
        source = source.strip("\n")
        cell_id = hashlib.sha256(f"{len(cells)}:{source}".encode()).hexdigest()[:12]
        cell = dict(cell_type=kind, id=cell_id, metadata={}, source=source.splitlines(True))
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    return dict(cells=cells, metadata={"kernelspec": {
        "display_name": "Python 3 (ipykernel)", "language": "python", "name": "python3"
    }}, nbformat=4, nbformat_minor=5)


def build_lesson(path, destination):
    notebook = build(path)
    # Only replace a directory this tool populated on a previous build.
    if destination.exists() and not (destination / "lesson.ipynb").is_file():
        raise ValueError(f"Choose an empty output location; {destination} already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp) / "new"
        shutil.copytree(path.parent, work, ignore=shutil.ignore_patterns(
            "lesson*.ipynb", "__pycache__", ".ipynb_checkpoints"))
        (work / "lesson.ipynb").write_text(
            json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        previous = Path(temp) / "previous"
        if destination.exists():
            destination.rename(previous)
        try:
            work.rename(destination)
        except OSError:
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
        nbformat.write(notebook, path.with_name("lesson.executed.ipynb"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lessons", nargs="*", type=Path, help="lesson.md paths (default: all catalogued Markdown lessons)")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "lesson-artifacts",
                        help="dedicated output tree for generated lesson folders")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="build all selected notebooks, then execute them")
    mode.add_argument("--execute-built", action="store_true", help="execute the existing build artifacts")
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
        notebook = destination / "lesson.ipynb"
        if not args.execute_built:
            print(f"Building {relative} -> {notebook}", flush=True)
            build_lesson(path, destination)
        notebooks.append(notebook)

    if args.execute or args.execute_built:
        failed = []
        for notebook in notebooks:
            print(f"Executing {notebook}", flush=True)
            try:
                execute(notebook, args.kernel)
            except Exception:
                traceback.print_exc()
                failed.append(str(notebook))
            else:
                print(f"Passed {notebook}", flush=True)
        if failed:
            sys.exit("Failed notebooks:\n" + "\n".join(failed))


if __name__ == "__main__":
    main()
