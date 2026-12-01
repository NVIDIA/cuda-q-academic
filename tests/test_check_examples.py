#!/usr/bin/env python3
"""Unit tests for ci/widgets/check_examples.py.

Run with: python3 tests/test_check_examples.py
"""

from __future__ import annotations

import json
import sys
import textwrap
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci" / "widgets"))

from check_examples import (  # noqa: E402
    PIP_COMMENT,
    check_examples,
    check_manifest,
    diff,
    displayed_snippet,
    main,
    notebook_ready,
    run,
)

GOOD_SOURCE = textwrap.dedent(
    """\
    # pip install cudaq
    import cudaq

    @cudaq.kernel
    def circuit():
        q = cudaq.qubit()
        x(q)

    print(cudaq.draw(circuit))
    """
)

GOOD_DOCUMENT = textwrap.dedent(
    """\
    <!DOCTYPE html>
    <html><body>
    <code class="snippet-code">%pip install cudaq
    <span class="tok-keyword">import</span> cudaq

    <span class="tok-decorator">@</span><span class="tok-decorator">cudaq</span><span class="tok-decorator">.</span><span class="tok-decorator">kernel</span>
    <span class="tok-keyword">def</span> <span class="tok-func">circuit</span>():
        q = cudaq.qubit()
        x(q)

    <span class="tok-builtin">print</span>(cudaq.draw(circuit))
    </code>
    </body></html>
    """
)


def write(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


class HelpersTest(unittest.TestCase):
    def test_notebook_ready_rewrites_only_leading_pip(self):
        self.assertEqual(notebook_ready("# pip install cudaq\nimport cudaq\n"), "%pip install cudaq\nimport cudaq\n")
        # no replacement if not present
        self.assertEqual(notebook_ready("import cudaq\n"), "import cudaq\n")
        # only the first line
        self.assertEqual(notebook_ready("# pip install cudaq\n# pip install comment\n"), "%pip install cudaq\n# pip install comment\n")

    def test_displayed_snippet_strips_tags_and_entities(self):
        self.assertEqual(displayed_snippet(GOOD_DOCUMENT), notebook_ready(GOOD_SOURCE))
        self.assertIsNone(displayed_snippet("<html></html>"))

    def test_pip_comment_pattern_requires_pip_space(self):
        self.assertTrue(PIP_COMMENT.match("# pip install cudaq"))
        self.assertIsNone(PIP_COMMENT.match("#pip install cudaq"))

    def test_diff_format(self):
        out = diff("a\nb\nc\n", "a\nb2\nc\n", "want", "got")
        self.assertIn("--- want", out)
        self.assertIn("+++ got", out)


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.r = Path(self.root.name)
        self.m = {
            "schema_version": 1,
            "examples": [
                {"widget_id": "a", "html": "a.html", "python": "widget-examples/a.py"}
            ],
        }
        write(self.r, "widget-examples/manifest.json", json.dumps(self.m))
        write(self.r, "widget-examples/a.py", GOOD_SOURCE)
        write(self.r, "a.html", GOOD_DOCUMENT)

    def tearDown(self):
        self.root.cleanup()

    def read(self, path: str):
        target = self.r / path
        return target.read_text(encoding="utf-8") if target.is_file() else None

    def test_valid_manifest(self):
        self.assertEqual(check_manifest(self.m, self.read), [])

    def test_wrong_schema_version(self):
        self.m["schema_version"] = 2
        errors = check_manifest(self.m, self.read)
        self.assertEqual(len(errors), 1)
        self.assertIn("schema_version 1", errors[0])

    def test_missing_file(self):
        (self.r / "widget-examples/a.py").unlink()
        (self.r / "a.html").unlink()
        errors = check_manifest(self.m, self.read)
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("a.html does not exist" in e for e in errors))
        self.assertTrue(any("widget-examples/a.py does not exist" in e for e in errors))

    def test_duplicate_widget_id(self):
        self.m["examples"].append({"widget_id": "a", "html": "b.html", "python": "widget-examples/b.py"})
        errors = check_manifest(self.m, lambda p: "")
        self.assertEqual(len(errors), 1)
        self.assertIn("duplicate widget_id", errors[0])

    def test_python_must_be_under_widget_examples(self):
        self.m["examples"][0]["python"] = "../other.py"
        errors = check_manifest(self.m, lambda p: "")
        self.assertEqual(len(errors), 1)
        self.assertIn("must be a .py file under widget-examples/", errors[0])


class ExamplesTest(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.r = Path(self.root.name)
        write(self.r, "widget-examples/manifest.json", json.dumps({
            "schema_version": 1,
            "examples": [
                {"widget_id": "a", "html": "a.html", "python": "widget-examples/a.py"},
            ],
        }))
        write(self.r, "widget-examples/a.py", GOOD_SOURCE)
        write(self.r, "a.html", GOOD_DOCUMENT)

    def tearDown(self):
        self.root.cleanup()

    def read(self, path: str) -> str | None:
        target = self.r / path
        return target.read_text(encoding="utf-8") if target.is_file() else None

    def test_good_example_passes(self):
        errors = check_examples(json.loads(self.read("widget-examples/manifest.json")), self.read, ["widget-examples/a.py"])
        self.assertEqual(errors, [])

    def test_drift_caught(self):
        html = self.read("a.html").replace("cudaq.draw", "cudaq.draw2")
        write(self.r, "a.html", html)
        errors = check_examples(json.loads(self.read("widget-examples/manifest.json")), self.read, ["widget-examples/a.py"])
        self.assertEqual(len(errors), 1)
        self.assertIn("does not match", errors[0])

    def test_syntax_error_caught(self):
        write(self.r, "widget-examples/a.py", "# pip install cudaq\nif True\n    pass\n")
        errors = check_examples(json.loads(self.read("widget-examples/manifest.json")), self.read, ["widget-examples/a.py"])
        self.assertEqual(len(errors), 1)
        # Assert the parts we produce, not CPython's wording: 3.11 reports
        # "invalid syntax" where 3.12 reports "expected ':'" for this source.
        self.assertIn("widget-examples/a.py", errors[0])
        self.assertIn("line 2", errors[0])

    def test_missing_pip_comment_caught(self):
        write(self.r, "widget-examples/a.py", "import cudaq\n")
        errors = check_examples(json.loads(self.read("widget-examples/manifest.json")), self.read, ["widget-examples/a.py"])
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("must start with a '# pip install" in e for e in errors))

    def test_unlisted_file_caught(self):
        write(self.r, "widget-examples/b.py", "# pip install cudaq\nimport cudaq\n")
        errors = check_examples(json.loads(self.read("widget-examples/manifest.json")), self.read, ["widget-examples/a.py", "widget-examples/b.py"])
        self.assertEqual(len(errors), 1)
        self.assertIn("not listed", errors[0])


class RunTest(unittest.TestCase):
    def test_missing_manifest(self):
        with TemporaryDirectory() as td:
            (Path(td) / "widget-examples").mkdir()
            errors = run(Path(td))
            self.assertEqual(len(errors), 1)
            self.assertIn("manifest.json does not exist", errors[0])

    def test_bad_json(self):
        with TemporaryDirectory() as td:
            d = Path(td)
            (d / "widget-examples").mkdir()
            (d / "widget-examples/manifest.json").write_text("{ not json ", encoding="utf-8")
            errors = run(d)
            self.assertEqual(len(errors), 1)
            self.assertIn("invalid JSON", errors[0])


class MainTest(unittest.TestCase):
    def test_main_exits_zero_for_good_tree(self):
        with TemporaryDirectory() as td:
            d = Path(td)
            (d / "widget-examples").mkdir()
            write(d, "widget-examples/manifest.json", json.dumps({
                "schema_version": 1,
                "examples": [{"widget_id": "a", "html": "a.html", "python": "widget-examples/a.py"}],
            }))
            write(d, "widget-examples/a.py", GOOD_SOURCE)
            write(d, "a.html", GOOD_DOCUMENT)
            self.assertEqual(main(["--root", str(d)]), 0)

    def test_main_exits_one_for_bad_tree(self):
        with TemporaryDirectory() as td:
            d = Path(td)
            (d / "widget-examples").mkdir()
            write(d, "widget-examples/manifest.json", json.dumps({
                "schema_version": 1,
                "examples": [{"widget_id": "a", "html": "a.html", "python": "widget-examples/a.py"}],
            }))
            write(d, "widget-examples/a.py", "# pip install cudaq\nif True\n    pass\n")
            write(d, "a.html", GOOD_DOCUMENT)
            self.assertEqual(main(["--root", str(d)]), 1)

    def test_skip_missing_exits_zero(self):
        with TemporaryDirectory() as td:
            self.assertEqual(main(["--root", td, "--skip-missing"]), 0)

    def test_missing_dir_exits_one_without_skip(self):
        with TemporaryDirectory() as td:
            self.assertEqual(main(["--root", td]), 1)


if __name__ == "__main__":
    unittest.main()
