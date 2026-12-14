from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile
from unittest.mock import patch

from ci.place_lesson_notebooks import place_notebooks
from utilities import lesson_to_notebook as builder


class MarkdownLessonTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lesson = self.root / "module" / "demo"
        self.lesson.mkdir(parents=True)
        self.path = self.lesson / "lesson.md"
        self.output = self.root / "build"
        (self.lesson / "scripts").mkdir()
        (self.lesson / "scripts" / "example.py").write_text("print(42)\n")
        (self.lesson / "plot.svg").write_text("<svg/>")
        self.lcu_source = builder.ROOT / "qis-examples/lcu-block-encoding/lesson.md"
        self.header = "```python\n# SPDX-License-Identifier: Apache-2.0\n```\n\n# Demo"
        self.exercise = ('[Exercise script](scripts/example.py)\n\n'
                         '```python\nrun_script("scripts/example.py")\n```\n')
        self.catalog = {"lessons": {
            "demo": {"source_kind": "local_markdown", "repo_path": "module/demo/lesson.md"},
            "existing": {"source_kind": "local_notebook", "repo_path": "existing.ipynb"},
        }}
        root_patch = patch.object(builder, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def run_cli(self, *args):
        (self.root / "curriculum.json").write_text(json.dumps(self.catalog))
        with patch("sys.argv", ["lesson_to_notebook", "--output-dir", str(self.output), *args]):
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                builder.main()

    def write_lesson(self, body=""):
        self.path.write_text(self.header + "\n\n" + body)

    def test_hidden_license_restored_before_title(self):
        self.path.write_text("<!--\n```python\n# SPDX-License-Identifier: Apache-2.0\n```\n-->\n\n# Demo")
        cells = builder.build(self.path).cells
        self.assertEqual([(c.cell_type, c.source) for c in cells], [
            ("code", "# SPDX-License-Identifier: Apache-2.0"), ("markdown", "# Demo")])

    def test_jupytext_preserves_alert_figure_and_exercise_order(self):
        self.write_lesson("> [!TIP]\n> ### Exercise 1\n>\n> ![Plot](plot.svg)\n\n" + self.exercise)
        cells = builder.build(self.path).cells
        self.assertIn(builder.GREEN_BOX, cells[-2].source)
        self.assertIn("![Plot](data:image/svg+xml;base64,PHN2Zy8+)", cells[-2].source)
        self.assertIn("[Exercise script](demo/scripts/example.py)", cells[-2].source)
        self.assertEqual(cells[-1].source, 'run_script("scripts/example.py")')

    def test_script_call_displays_output_and_propagates_failure(self):
        self.write_lesson(self.exercise)
        script = self.lesson / "scripts" / "example.py"
        script.write_text('print("exercise started")\nraise ValueError("numerical check failed")\n')
        cells = builder.build(self.path)["cells"]
        capture = StringIO()
        namespace = {}
        # Run the real lesson launcher against an intentionally failing script.
        launcher = builder.read_lesson(self.lcu_source).cells[6].source
        launcher = launcher.replace("lcu-block-encoding", "demo")
        with chdir(self.lesson.parent), redirect_stdout(capture):
            exec(launcher, namespace)
            with self.assertRaises(subprocess.CalledProcessError):
                exec(cells[-1].source, namespace)
        self.assertIn("exercise started", capture.getvalue())
        self.assertIn("numerical check failed", capture.getvalue())

    def test_build_refreshes_only_artifacts(self):
        self.write_lesson(self.exercise)
        self.run_cli()
        artifact = self.output / "module/demo.ipynb"
        original = artifact.read_bytes()
        script = self.lesson / "scripts/example.py"
        script.write_text("print(43)\n")
        self.run_cli()
        self.assertEqual(original, artifact.read_bytes())
        self.assertEqual((artifact.parent / "demo/scripts/example.py").read_bytes(), script.read_bytes())
        self.write_lesson("Revised description.")
        self.run_cli()
        self.assertNotEqual(original, artifact.read_bytes())
        self.assertFalse(self.path.with_suffix(".ipynb").exists())

    def test_public_copy_uses_the_clean_catalogued_build(self):
        self.output = self.root / "lesson-artifacts"
        self.write_lesson("Ready to publish")
        self.run_cli()
        bundle = self.output / "module"
        (bundle / "demo.executed.ipynb").write_text("execution output")
        paths = place_notebooks(self.root)
        self.assertEqual(paths, [Path("module/demo.ipynb")])
        self.assertEqual((self.root / paths[0]).read_bytes(),
                         (bundle / "demo.ipynb").read_bytes())
        self.assertFalse((self.root / "module/demo.executed.ipynb").exists())

    def test_colab_downloads_the_lesson_and_runs_it_after_restart(self):
        self.write_lesson(self.exercise)
        repository = self.root / "main.zip"
        folder = "cuda-q-academic-main/module/demo"
        with ZipFile(repository, "w") as archive:
            for path in self.lesson.rglob("*"):
                if path.is_file():
                    archive.write(path, f"{folder}/{path.relative_to(self.lesson)}")
            archive.writestr("cuda-q-academic-main/other/lesson.md", "# Different lesson")
        cells = builder.read_lesson(self.lcu_source).cells
        setup = cells[2].source.replace("qis-examples/lcu-block-encoding", "module/demo").splitlines(keepends=True)
        self.assertTrue(all(line.startswith("#") for line in setup))
        self.assertIn("# %pip install cudaq cudaq-algorithms numpy\n", setup)
        content = self.root / "content"
        content.mkdir()
        download = "".join(line.removeprefix("# ") for line in setup
                           if line.startswith("# ") and not line.startswith("# %pip"))
        # Supply a GitHub-shaped repository archive and a stand-in for /content.
        with patch("urllib.request.urlretrieve", return_value=(repository, None)) as fetch:
            exec(download.replace("'/content'", repr(str(content))), {})
        fetch.assert_called_once_with("https://github.com/NVIDIA/cuda-q-academic/archive/refs/heads/main.zip")
        self.assertFalse((content / "cuda-q-academic-main/other").exists())
        with chdir(content), redirect_stdout(StringIO()) as output:
            fresh_kernel = {}
            folder_cell = cells[4].source.splitlines()
            self.assertTrue(all(line.startswith("# ") for line in folder_cell))
            select_folder = "\n".join(line.removeprefix("# ") for line in folder_cell)
            exec(select_folder.replace("qis-examples/lcu-block-encoding", "module/demo").replace("/content", str(content)), fresh_kernel)
            self.assertEqual(Path.cwd(), content / folder)
            self.assertNotIn("/content", cells[6].source)
            exec(cells[6].source, fresh_kernel)
            exec('run_script("scripts/example.py")', fresh_kernel)
        self.assertEqual(output.getvalue().strip(), "42")

    def test_missing_or_mismatched_exercise_and_figure_fail_build(self):
        for text in ("![Missing](missing.svg)", '[Exercise script](scripts/example.py)',
                     self.exercise.replace('run_script("scripts/example.py")',
                                           'run_script("scripts/missing.py")'),
                     self.exercise.replace('[Exercise script]', '[wrong link]')):
            with self.subTest(text=text):
                self.write_lesson(text)
                with self.assertRaises(ValueError):
                    builder.build(self.path)

    def test_standalone_check_uses_built_scripts_and_reports_failures(self):
        self.write_lesson(self.exercise)
        self.run_cli()
        self.run_cli("--test-scripts")
        (self.output / "module/demo/scripts/example.py").write_text("raise SystemExit(3)")
        with self.assertRaisesRegex(SystemExit, "Failed script bundles"):
            self.run_cli("--test-scripts")

    def test_execute_built_uses_original_artifact_and_continues_after_failure(self):
        self.write_lesson()
        second = self.lesson.with_name("next")
        second.mkdir()
        (second / "lesson.md").write_bytes(self.path.read_bytes())
        self.catalog["lessons"]["next"] = {
            "source_kind": "local_markdown", "repo_path": "module/next/lesson.md"}
        self.run_cli()
        notebooks = sorted(self.output.glob("module/*.ipynb"))
        self.assertEqual(len(notebooks), 2)
        original = [nb.read_bytes() for nb in notebooks]
        self.run_cli()
        self.assertEqual(original, [nb.read_bytes() for nb in notebooks])
        self.path.write_text("edited after the build")
        with patch.object(builder, "execute", side_effect=[RuntimeError("test failure"), None]) as run:
            with self.assertRaisesRegex(SystemExit, "Failed notebooks"):
                self.run_cli("--execute-built")
        self.assertEqual([call.args[0] for call in run.call_args_list], notebooks)
        self.assertEqual(original, [nb.read_bytes() for nb in notebooks])


if __name__ == "__main__":
    unittest.main()
