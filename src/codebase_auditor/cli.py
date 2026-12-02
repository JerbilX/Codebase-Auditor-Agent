# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""CLI entrypoint for codebase-audit."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .issue_creator import create_issues_from_report
from .models import ScanThresholds
from .scanner import scan_repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codebase-audit",
        description="Read-only codebase metrics scanner and audit issue helper.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="Scan a local repository and output JSON metrics.")
    scan_p.add_argument("repo_path", nargs="?", default=".", help="Path to local repository.")
    scan_p.add_argument("--out", help="Optional output file path for JSON context.")
    scan_p.add_argument("--file-warn-loc", type=int, default=800)
    scan_p.add_argument("--file-critical-loc", type=int, default=1500)
    scan_p.add_argument("--fn-warn-loc", type=int, default=80)
    scan_p.add_argument("--fn-critical-loc", type=int, default=150)
    scan_p.add_argument("--top-functions", type=int, default=25)
    scan_p.add_argument(
        "--run-checks",
        action="store_true",
        help="Run detected test suites and linters in read-only mode.",
    )

    issues_p = sub.add_parser(
        "create-issues",
        help="Propose or create GitHub Issues from an audit_report.json (--dry-run by default).",
    )
    issues_p.add_argument("report_json", help="Path to audit_report.json.")
    issues_p.add_argument("--repo", help="Optional owner/repo for gh issue create.")
    issues_p.add_argument(
        "--min-priority",
        choices=["HIGH", "MEDIUM", "LOW"],
        default="HIGH",
        help="Minimum finding priority to include (default: HIGH).",
    )
    issues_p.add_argument(
        "--confirm",
        action="store_true",
        help="Actually create issues on GitHub. Without this flag, runs in dry-run mode.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "scan":
        thresholds = ScanThresholds(
            file_warn_loc=args.file_warn_loc,
            file_critical_loc=args.file_critical_loc,
            function_warn_loc=args.fn_warn_loc,
            function_critical_loc=args.fn_critical_loc,
        )
        context = scan_repository(
            args.repo_path,
            thresholds=thresholds,
            run_checks=args.run_checks,
            top_functions=args.top_functions,
        )
        payload = json.dumps(context.to_dict(), indent=2, ensure_ascii=False)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload + "\n", encoding="utf-8")
        else:
            print(payload)
        return 0

    if args.command == "create-issues":
        results = create_issues_from_report(
            args.report_json,
            repo=args.repo,
            min_priority=args.min_priority,
            confirm=args.confirm,
        )
        print(json.dumps([asdict(r) for r in results], indent=2, ensure_ascii=False))
        has_errors = any(r.status == "error" for r in results)
        return 1 if has_errors else 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
