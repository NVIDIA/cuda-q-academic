"""Copy the clean notebook from each CI build bundle into its module folder."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess


def place_notebooks(root):
    lessons = json.loads((root / "curriculum.json").read_text())["lessons"]
    placed = []
    for lesson in lessons.values():
        if lesson["source_kind"] != "local_markdown":
            continue
        source = Path(lesson["repo_path"])
        if source.is_absolute() or ".." in source.parts or source.name != "lesson.md":
            raise ValueError(f"Invalid Markdown lesson path: {source}")
        if not (root / source).is_file():
            raise FileNotFoundError(root / source)
        notebook = source.parent.with_name(source.parent.name + ".ipynb")
        shutil.copyfile(root / "lesson-artifacts" / notebook, root / notebook)
        placed.append(notebook)
    return placed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", action="store_true", help="stage just the generated notebooks in Git")
    root = Path(__file__).resolve().parents[1]
    args = parser.parse_args()
    notebooks = place_notebooks(root)
    if args.stage and notebooks:
        subprocess.run(["git", "add", "--", *notebooks], cwd=root, check=True)
