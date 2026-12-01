"""Unit tests for ci/widgets/run_examples.py.

Run with: python3 tests/test_run_examples.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci" / "widgets"))

from run_examples import (  # noqa: E402
    ENVIRONMENTS,
    declared_packages,
    environment_for,
    group_examples,
    main,
    run_example,
)


def manifest_for(*names: str) -> dict:
    return {
        "schema_version": 1,
        "examples": [{"widget_id": n, "html": f"{n}.html", "python": f"widget-examples/{n}.py"} for n in names],
    }


class DeclaredPackagesTest(unittest.TestCase):
    def test_reads_the_leading_pip_comment(self):
        self.assertEqual(declared_packages("# pip install cudaq qutip\nprint(1)\n"), ["cudaq", "qutip"])

    def test_returns_empty_without_the_comment(self):
        self.assertEqual(declared_packages("import cudaq\n"), [])
        self.assertEqual(declared_packages(""), [])

    def test_only_the_first_line_counts(self):
        self.assertEqual(declared_packages("import cudaq\n# pip install cudaq\n"), [])


class EnvironmentForTest(unittest.TestCase):
    def test_assigns_each_known_dependency_set(self):
        self.assertEqual(environment_for(["cudaq"]), "general")
        self.assertEqual(environment_for(["cudaq", "qutip", "matplotlib"]), "general")
        self.assertEqual(environment_for(["cudaq", "scipy"]), "general")
        self.assertEqual(environment_for(["cudaq-qec"]), "qec")
        self.assertEqual(environment_for(["cudaq==0.15.1", "cudaq-algorithms==0.1.0", "pyscf"]), "chemistry")

    def test_pinned_chemistry_never_collapses_into_general(self):
        # The pinned CUDA-Q build must stay isolated; a bare "cudaq" must not
        # satisfy it and its pinned spec must not satisfy general.
        self.assertNotEqual(environment_for(["cudaq==0.15.1"]), "general")

    def test_unknown_dependency_is_unassignable(self):
        self.assertIsNone(environment_for(["cudaq", "tensorflow"]))
        self.assertIsNone(environment_for(["somethingelse"]))


class GroupExamplesTest(unittest.TestCase):
    def test_groups_by_declared_environment(self):
        sources = {
            "widget-examples/a.py": "# pip install cudaq\n",
            "widget-examples/b.py": "# pip install cudaq-qec\n",
            "widget-examples/c.py": "# pip install cudaq==0.15.1 cudaq-algorithms==0.1.0 pyscf\n",
        }
        groups, errors = group_examples(manifest_for("a", "b", "c"), sources.get)
        self.assertEqual(errors, [])
        self.assertEqual(groups["general"], ["widget-examples/a.py"])
        self.assertEqual(groups["qec"], ["widget-examples/b.py"])
        self.assertEqual(groups["chemistry"], ["widget-examples/c.py"])

    def test_reports_a_new_dependency_instead_of_guessing(self):
        groups, errors = group_examples(
            manifest_for("a"), {"widget-examples/a.py": "# pip install cudaq tensorflow\n"}.get
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("not covered by exactly one environment", errors[0])
        self.assertEqual(groups["general"], [])

    def test_reports_a_missing_file_and_a_missing_pip_comment(self):
        _, errors = group_examples(manifest_for("a", "b"), {"widget-examples/b.py": "import cudaq\n"}.get)
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("does not exist" in e for e in errors))
        self.assertTrue(any("missing a leading" in e for e in errors))

    def test_every_environment_is_represented(self):
        groups, _ = group_examples(manifest_for(), lambda path: None)
        self.assertEqual(set(groups), set(ENVIRONMENTS))


class RunExampleTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.r = Path(self.root.name)
        (self.r / "widget-examples").mkdir()

    def tearDown(self):
        self.root.cleanup()

    def write(self, name: str, body: str) -> str:
        path = f"widget-examples/{name}"
        (self.r / path).write_text(body, encoding="utf-8")
        return path

    def test_passes_a_working_example(self):
        path = self.write("ok.py", "print('fine')\n")
        self.assertIsNone(run_example(path, self.r, timeout=30))

    def test_fails_on_a_missing_api_and_reports_the_traceback(self):
        # Stands in for a renamed or removed CUDA-Q API.
        path = self.write("broken.py", "import json\njson.no_such_api()\n")
        error = run_example(path, self.r, timeout=30)
        self.assertIn("exited 1", error)
        self.assertIn("no_such_api", error)

    def test_fails_on_a_hang(self):
        path = self.write("hang.py", "import time\ntime.sleep(30)\n")
        self.assertIn("timed out", run_example(path, self.r, timeout=1))

    def test_runs_matplotlib_headless(self):
        path = self.write("backend.py", "import os\nassert os.environ['MPLBACKEND'] == 'Agg'\n")
        self.assertIsNone(run_example(path, self.r, timeout=30))


class CommandLineTest(unittest.TestCase):
    def test_skip_missing_succeeds_without_the_directory(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(main(["--root", empty, "--group", "general", "--skip-missing"]), 0)

    def test_missing_directory_fails_without_skip_missing(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(main(["--root", empty, "--group", "general"]), 1)

    def test_requirements_prints_pip_arguments(self):
        self.assertEqual(main(["--requirements", "qec"]), 0)
        self.assertEqual(main(["--requirements", "nope"]), 2)

    def test_list_prints_environments(self):
        self.assertEqual(main(["--list"]), 0)

    def test_unknown_group_is_rejected(self):
        root = tempfile.TemporaryDirectory()
        base = Path(root.name)
        (base / "widget-examples").mkdir()
        (base / "widget-examples/manifest.json").write_text('{"schema_version": 1, "examples": []}')
        try:
            self.assertEqual(main(["--root", str(base), "--group", "sideways"]), 2)
        finally:
            root.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=1)
