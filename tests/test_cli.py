import json
import tempfile
import unittest
from pathlib import Path

from codebase_auditor.cli import main


class TestCli(unittest.TestCase):
    def test_cli_scan_writes_json_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
            out_file = Path(tmp) / "nested" / "dir" / "context.json"

            code = main(["scan", str(root), "--out", str(out_file)])
            self.assertEqual(code, 0)
            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["source_files"], 1)
            self.assertEqual(data["longest_functions"][0]["symbol"], "hello")

    def test_cli_create_issues_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_file = Path(tmp) / "report.json"
            report_file.write_text(
                json.dumps(
                    {
                        "findings": [
                            {
                                "id": "AUD-1",
                                "priority": "HIGH",
                                "file": "a.py",
                                "proposed_issue": {"title": "fix: test", "body": "body"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            code = main(["create-issues", str(report_file)])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
