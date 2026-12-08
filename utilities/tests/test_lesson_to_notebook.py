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

    def test_commented_colab_setup_loads_the_matching_artifact(self):
        self.path.write_text("<!-- notebook: prose -->\n# Demo\n"
                             "<!-- notebook: code scripts/example.py -->\n")
        self.run_cli()
        archive = self.root / "job.zip"
        with ZipFile(archive, "w") as bundle:
            for path in self.output.rglob("*"):
                if path.is_file():
                    bundle.write(path, Path("lesson-artifacts") / path.relative_to(self.output))
        setup = builder.build(self.path)["cells"][2]["source"]
        self.assertTrue(all(line.startswith("#") for line in setup))
        self.assertIn("# %pip install cudaq cudaq-algorithms numpy\n", setup)
        # Colab supplies the uploaded ZIP and /content. Exercise the actual
        # extraction lines using a temporary filesystem in their place.
        extract = "".join(line.removeprefix("# ") for line in setup
                          if line.startswith(("# with ", "#     ")))
        destination = self.root / "content"
        exec(extract.replace("'/content'", repr(str(destination))),
             {"ZipFile": ZipFile, "uploaded": {str(archive): b""}})
        script = destination / "lesson-artifacts/module/demo/scripts/example.py"
        self.assertEqual(script.read_bytes(), (self.lesson / "scripts/example.py").read_bytes())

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
