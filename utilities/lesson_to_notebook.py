"""Convert lesson Markdown to adjacent, output-free Jupyter notebooks.

Usage: python utilities/lesson_to_notebook.py path/to/lesson.md [...]
A standalone [Run example](exercise/example.py) link includes the editable
script. Python fences become code cells, including fences inside block quotes.
Use a text fence for illustrative fragments that need additional context.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^(?P<quote>(?:> ?)*)(?P<ticks>`{3,}|~{3,})(?P<info>[^\n]*)$")
EXAMPLE = re.compile(r"\[Run example\]\(([^)]+\.py)\)")


def lesson_cells(path):
    lines = iter(path.read_text(encoding="utf-8").splitlines())
    prose = []
    for line in lines:
        example = EXAMPLE.fullmatch(line)
        fence = FENCE.fullmatch(line)
        if example:
            code = (path.parent / example[1]).read_text(encoding="utf-8")
        elif fence:
            block = []
            for body in lines:
                unquoted = body.removeprefix(fence['quote']).rstrip()
                if re.fullmatch(fence['ticks'][0] + '{' + str(len(fence['ticks'])) + ',}', unquoted):
                    break
                block.append(body)
            else:
                raise ValueError(f"Unclosed fence in {path}: {line}")
            if fence['info'].strip() != 'python':
                prose.extend([line, *block, body])
                continue
            code = '\n'.join(row.removeprefix(fence['quote']) if row != '>' else '' for row in block)
        else:
            if line.startswith("## ") and prose:
                yield "markdown", "\n".join(prose)
                prose.clear()
            prose.append(line)
            continue
        if prose:
            yield 'markdown', '\n'.join(prose)
            prose.clear()
        yield 'code', code
    yield 'markdown', '\n'.join(prose)


def convert(path):
    template = json.loads((ROOT / 'notebook_template.ipynb').read_text())
    license_text = ''.join(template['cells'][0]['source'])
    entries = [('code', license_text)]
    content = iter(lesson_cells(path))
    first_kind, intro = next(content)
    if first_kind != "markdown" or not intro.startswith("# "):
        raise ValueError(f"{path} must begin with a lesson title")
    entries.append(("markdown", intro))
    entries.append(("code",
        "# Optional Google Colab setup: open the notebook with its lesson folder available.\n"
        "# %pip install cudaq==0.15.0 cudaq-algorithms==0.1.0"
        + (" pyscf" if "PySCF" in intro else "")))
    entries.append(("markdown", "If you installed packages above, restart the kernel before running the examples."))
    entries.append(("code",
        "import sys\nfrom pathlib import Path\n\n"
        "# Exercises import helpers from this lesson folder.\n"
        "exercise_dir = str(Path('exercise').resolve())\n"
        "if exercise_dir not in sys.path:\n    sys.path.insert(0, exercise_dir)"))
    section = 0
    for kind, source in content:
        if kind == "markdown" and source.startswith("## "):
            section += 1
            source = f"---\n\n## {section}. {source[3:]}"
        entries.append((kind, source))
    cells = []
    for kind, source in entries:
        source = source.strip('\n')
        if not source.strip():
            continue
        cell_id = hashlib.sha256(f'{len(cells)}:{source}'.encode()).hexdigest()[:12]
        cell = dict(cell_type=kind, id=cell_id, metadata={}, source=source.splitlines(True))
        if kind == 'code':
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    notebook = dict(cells=cells, metadata={'kernelspec': {
        'display_name': 'Python 3 (ipykernel)', 'language': 'python', 'name': 'python3'
    }}, nbformat=4, nbformat_minor=5)
    path.with_suffix('.ipynb').write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lessons', nargs='+', type=Path)
    for lesson in parser.parse_args().lessons:
        convert(lesson)
