import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from codebase_auditor.models import ScanThresholds
from codebase_auditor.scanner import _run_tool_checks, scan_repository


class TestScanner(unittest.TestCase):
    def test_scan_source_test_governance_and_functions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "adr").mkdir(parents=True)
            (root / ".agents" / "rules").mkdir(parents=True)
            (root / "src").mkdir()
            (root / "tests").mkdir()

            (root / "docs" / "adr" / "0001-base.md").write_text("# ADR\n", encoding="utf-8")
            (root / ".agents" / "rules" / "style.md").write_text("# Rule\n", encoding="utf-8")
            (root / "CONTRIBUTING.md").write_text("# Contrib\n", encoding="utf-8")
            (root / "README.md").write_text("# Repo\n", encoding="utf-8")

            py_lines = ["def big_py():\n"] + ["    x = 1\n"] * 10
            (root / "src" / "app.py").write_text("".join(py_lines), encoding="utf-8")

            lua_lines = [
                "local function big_lua()\n",
                "  if true then\n",
                "    return 1\n",
                "  end\n",
                "end\n",
            ]
            (root / "src" / "ui.lua").write_text("".join(lua_lines), encoding="utf-8")

            ts_lines = [
                "export function bigTs() {\n",
                "  const a = 1;\n",
                "  return a;\n",
                "}\n",
            ]
            (root / "src" / "widget.ts").write_text("".join(ts_lines), encoding="utf-8")
            (root / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

            thresholds = ScanThresholds(file_warn_loc=8, file_critical_loc=20, function_warn_loc=6)
            ctx = scan_repository(root, thresholds=thresholds, run_checks=False)

            self.assertEqual(ctx.summary["source_files"], 3)
            self.assertEqual(ctx.summary["test_files"], 1)
            self.assertEqual(ctx.summary["monolith_files_count"], 1)
            self.assertEqual(ctx.source_files_by_loc[0].path, "src/app.py")
            self.assertEqual(ctx.source_files_by_loc[0].monolith_level, "warn")
            self.assertEqual(ctx.test_files_by_loc[0].path, "tests/test_app.py")

            self.assertEqual(ctx.governance.adrs, ["docs/adr/0001-base.md"])
            self.assertEqual(ctx.governance.rules, [".agents/rules/style.md"])
            self.assertEqual(ctx.governance.contributing, "CONTRIBUTING.md")
            self.assertEqual(ctx.governance.readmes, ["README.md"])

            fn_symbols = {f.symbol: f for f in ctx.longest_functions}
            self.assertIn("big_py", fn_symbols)
            self.assertEqual(fn_symbols["big_py"].loc, 11)
            self.assertIn("big_lua", fn_symbols)
            self.assertEqual(fn_symbols["big_lua"].loc, 5)
            self.assertIn("bigTs", fn_symbols)
            self.assertEqual(fn_symbols["bigTs"].loc, 4)

    def test_scan_missing_path_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            scan_repository("/nonexistent/path/for/codebase_auditor")

    def test_run_unittest_prepends_src_to_pythonpath(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src_dir = root / "src"
            pkg_dir = src_dir / "sample_pkg"
            tests_dir = root / "tests"
            pkg_dir.mkdir(parents=True)
            tests_dir.mkdir()
            (pkg_dir / "__init__.py").write_text("VALUE = 42\n", encoding="utf-8")
            (tests_dir / "test_sample.py").write_text(
                "import os\n"
                "import unittest\n"
                "from sample_pkg import VALUE\n\n"
                "class TestSample(unittest.TestCase):\n"
                "    def test_import_and_env(self) -> None:\n"
                "        self.assertEqual(VALUE, 42)\n"
                "        parts = os.environ['PYTHONPATH'].split(os.pathsep)\n"
                f"        self.assertEqual(parts[0], {str(src_dir)!r})\n",
                encoding="utf-8",
            )

            clean_env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            with mock.patch.dict(os.environ, clean_env, clear=True):
                results = _run_tool_checks(root, ["unittest"])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].tool, "unittest")
            self.assertEqual(results[0].status, "pass", results[0].summary)

    def test_run_unittest_preserves_existing_pythonpath(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            src_dir = root / "src"
            tests_dir = root / "tests"
            src_dir.mkdir()
            tests_dir.mkdir()
            existing = "/custom/existing/path"
            (tests_dir / "test_env.py").write_text(
                "import os\n"
                "import unittest\n\n"
                "class TestEnv(unittest.TestCase):\n"
                "    def test_order(self) -> None:\n"
                f"        expected = {f'{src_dir}{os.pathsep}{existing}'!r}\n"
                "        self.assertEqual(os.environ.get('PYTHONPATH'), expected)\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, {"PYTHONPATH": existing}, clear=False):
                results = _run_tool_checks(root, ["unittest"])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].tool, "unittest")
            self.assertEqual(results[0].status, "pass", results[0].summary)

    def test_run_unittest_without_src_keeps_env_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            tests_dir = root / "tests"
            tests_dir.mkdir()
            existing = "/custom/only/path"
            (tests_dir / "test_no_src.py").write_text(
                "import os\n"
                "import unittest\n\n"
                "class TestNoSrc(unittest.TestCase):\n"
                "    def test_unchanged(self) -> None:\n"
                f"        self.assertEqual(os.environ.get('PYTHONPATH'), {existing!r})\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, {"PYTHONPATH": existing}, clear=False):
                results = _run_tool_checks(root, ["unittest"])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].tool, "unittest")
            self.assertEqual(results[0].status, "pass", results[0].summary)


if __name__ == "__main__":
    unittest.main()
