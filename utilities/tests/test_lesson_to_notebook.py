from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile
from unittest.mock import patch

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
        (self.root / "notebook_template.ipynb").write_bytes(
            (builder.ROOT / "notebook_template.ipynb").read_bytes())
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

    def test_three_components_preserve_order_and_ignore_markers_in_fences(self):
        prose = "# Demo\n\n```markdown\n<!-- notebook: figure -->\n```"
        self.path.write_text(
            "<!-- notebook: prose -->\n" + prose + "\n"
            "<!-- notebook: figure -->\n![Plot](plot.svg)\n"
            "<!-- notebook: code scripts/example.py -->\n"
            "[Exercise script](scripts/example.py)\n"
            "<!-- notebook: prose -->\n## Next\n"
            "<!-- notebook: code scripts/example.py -->\n")
        source = "scripts/example.py"
        figure = "data:image/svg+xml;base64,PHN2Zy8+"
        code = ('code', 'run_script("scripts/example.py")')
        link = ("markdown", f"View the full script: [`scripts/example.py`]({source}).")
        self.assertEqual(list(builder.lesson_cells(self.path)), [
            ("markdown", prose), ("markdown", f"![Plot]({figure})"), link,
            code, ("markdown", "## Next"), link, code])

    def test_script_call_displays_output_and_propagates_failure(self):
        self.path.write_text("<!-- notebook: prose -->\n# Demo\n"
                             "<!-- notebook: code scripts/example.py -->\n")
        script = self.lesson / "scripts" / "example.py"
        script.write_text('print("exercise started")\nraise ValueError("numerical check failed")\n')
        cells = builder.build(self.path)["cells"]
        capture = StringIO()
        namespace = {}
        with chdir(self.lesson), redirect_stdout(capture):
            exec("".join(cells[4]["source"]), namespace)
            with self.assertRaises(subprocess.CalledProcessError):
                exec("".join(cells[-1]["source"]), namespace)
        self.assertIn("exercise started", capture.getvalue())
        self.assertIn("numerical check failed", capture.getvalue())

    def test_build_refreshes_only_artifacts(self):
        self.path.write_text("<!-- notebook: prose -->\n# Demo\n"
                             "<!-- notebook: code scripts/example.py -->\n")
        self.run_cli()
        artifact = self.output / "module/demo/lesson.ipynb"
        original = artifact.read_bytes()
        script = self.lesson / "scripts/example.py"
        script.write_text("print(43)\n")
        self.run_cli()
        self.assertEqual(original, artifact.read_bytes())
        self.assertEqual((artifact.parent / "scripts/example.py").read_bytes(), script.read_bytes())
        self.path.write_text("<!-- notebook: prose -->\n# Revised\n")
        self.run_cli()
        self.assertNotEqual(original, artifact.read_bytes())
        self.assertFalse(self.path.with_suffix(".ipynb").exists())

    def test_colab_downloads_the_lesson_and_runs_it_after_restart(self):
        self.path.write_text("<!-- notebook: prose -->\n# Demo\n"
                             "<!-- notebook: code scripts/example.py -->\n")
        repository = self.root / "main.zip"
        folder = "cuda-q-academic-main/module/demo"
        with ZipFile(repository, "w") as archive:
            for path in self.lesson.rglob("*"):
                if path.is_file():
                    archive.write(path, f"{folder}/{path.relative_to(self.lesson)}")
            archive.writestr("cuda-q-academic-main/other/lesson.md", "# Different lesson")
        cells = builder.build(self.path)["cells"]
        setup = cells[2]["source"]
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
            exec("".join(cells[4]["source"]).replace("/content", str(content)), fresh_kernel)
            self.assertEqual(Path.cwd(), content / folder)
            exec("".join(cells[-1]["source"]), fresh_kernel)
        self.assertEqual(output.getvalue().strip(), "42")

    def test_invalid_sources_cannot_silently_drop_code_or_figures(self):
        for marker in (
            "<!-- notebook: typo -->",
            "[Exercise script](scripts/example.py)",
            "![Plot](plot.svg)",
            "<!-- notebook: figure -->\n![Missing](missing.svg)",
            "<!-- notebook: code scripts/../outside.py -->",
            "<!-- notebook: code scripts/missing.py -->",
            "<!-- notebook: code scripts/example.py -->\n[Exercise script](scripts/other.py)",
        ):
            with self.subTest(marker=marker):
                self.path.write_text("<!-- notebook: prose -->\n# Demo\n" + marker + "\n")
                with self.assertRaises(ValueError):
                    builder.build(self.path)

    def test_execute_built_uses_original_artifact_and_continues_after_failure(self):
        self.path.write_text("<!-- notebook: prose -->\n# Demo\n")
        second = self.lesson.with_name("next")
        second.mkdir()
        (second / "lesson.md").write_bytes(self.path.read_bytes())
        self.catalog["lessons"]["next"] = {
            "source_kind": "local_markdown", "repo_path": "module/next/lesson.md"}
        self.run_cli()
        notebooks = sorted(self.output.rglob("lesson.ipynb"))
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
