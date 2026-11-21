import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from codebase_auditor.issue_creator import create_issues_from_report


class TestIssueCreator(unittest.TestCase):
    def _write_report(self, path: Path) -> None:
        report = {
            "repo_root": "/tmp/repo",
            "summary": "Resumen",
            "findings": [
                {
                    "id": "AUD-001",
                    "priority": "HIGH",
                    "file": "src/a.py",
                    "start_line": 1,
                    "end_line": 200,
                    "symbol": "monolith",
                    "evidence": "200 LOC",
                    "impact": "Alta",
                    "proposed_issue": {
                        "title": "refactor(a): dividir monolith",
                        "body": "Detalle",
                        "labels": ["tech-debt"],
                    },
                },
                {
                    "id": "AUD-002",
                    "priority": "LOW",
                    "file": "README.md",
                    "start_line": 1,
                    "end_line": 10,
                    "symbol": "-",
                    "evidence": "Desactualizado",
                    "impact": "Baja",
                },
            ],
        }
        path.write_text(json.dumps(report), encoding="utf-8")

    @patch("codebase_auditor.issue_creator.subprocess.run")
    def test_dry_run_by_default_does_not_call_gh(self, mock_run: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.json"
            self._write_report(report_path)

            results = create_issues_from_report(report_path, min_priority="HIGH", confirm=False)

            mock_run.assert_not_called()
            self.assertEqual([r.status for r in results], ["dry-run", "skipped"])

    @patch("codebase_auditor.issue_creator.subprocess.run")
    def test_confirm_creates_issue_via_gh(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="https://github.com/JerbilX/Test/issues/42\n",
            stderr="",
        )
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.json"
            self._write_report(report_path)

            results = create_issues_from_report(
                report_path, repo="JerbilX/Test", min_priority="HIGH", confirm=True
            )

            mock_run.assert_called_once()
            cmd = mock_run.call_args[0][0]
            self.assertEqual(cmd[:3], ["gh", "issue", "create"])
            self.assertIn("--repo", cmd)
            self.assertIn("JerbilX/Test", cmd)
            self.assertEqual(results[0].status, "created")
            self.assertEqual(results[0].url_or_detail, "https://github.com/JerbilX/Test/issues/42")

    @patch("codebase_auditor.issue_creator.subprocess.run", side_effect=FileNotFoundError("gh not found"))
    def test_confirm_handles_missing_gh_binary(self, mock_run: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.json"
            self._write_report(report_path)

            results = create_issues_from_report(report_path, min_priority="HIGH", confirm=True)

            mock_run.assert_called_once()
            self.assertEqual(results[0].status, "error")
            self.assertIn("gh not found", results[0].url_or_detail)


if __name__ == "__main__":
    unittest.main()
