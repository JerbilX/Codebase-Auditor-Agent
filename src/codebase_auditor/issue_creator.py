# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Optional GitHub Issue creation from approved audit findings (--dry-run by default)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class IssueCreationResult:
    """Outcome for a single proposed issue from an audit report."""

    finding_id: str
    priority: str
    title: str
    status: str  # "dry-run" | "created" | "skipped" | "error"
    url_or_detail: str


def _build_issue_payload(finding: dict[str, Any]) -> tuple[str, str, list[str]]:
    proposed = finding.get("proposed_issue") or {}
    title = str(proposed.get("title") or "").strip()
    body = str(proposed.get("body") or "").strip()
    labels = [str(lbl).strip() for lbl in (proposed.get("labels") or []) if str(lbl).strip()]

    if not title:
        symbol = finding.get("symbol") or finding.get("file") or "codebase"
        title = f"refactor: atender hallazgo {finding.get('id', 'AUD')} en {symbol}"

    if not body:
        body = (
            f"### Contexto / Evidencia\n"
            f"- **Prioridad:** {finding.get('priority', 'MEDIUM')}\n"
            f"- **Archivo:** `{finding.get('file', '')}` "
            f"(L{finding.get('start_line', '?')}-L{finding.get('end_line', '?')})\n"
            f"- **Símbolo:** `{finding.get('symbol', '-')}`\n"
            f"- **Evidencia:** {finding.get('evidence', '')}\n"
            f"- **Impacto:** {finding.get('impact', '')}\n"
        )
    return title, body, labels


def create_issues_from_report(
    report_path: str | Path,
    repo: str | None = None,
    min_priority: str = "HIGH",
    confirm: bool = False,
) -> list[IssueCreationResult]:
    """Create GitHub Issues for findings meeting min_priority.

    Operates in dry-run mode unless confirm=True is explicitly provided.
    """
    priority_rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    min_rank = priority_rank.get(min_priority.upper(), 3)

    data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    findings = data.get("findings") or []
    results: list[IssueCreationResult] = []

    for finding in findings:
        finding_id = str(finding.get("id") or "AUD-?")
        priority = str(finding.get("priority") or "LOW").upper()
        title, body, labels = _build_issue_payload(finding)

        if priority_rank.get(priority, 0) < min_rank:
            results.append(
                IssueCreationResult(
                    finding_id=finding_id,
                    priority=priority,
                    title=title,
                    status="skipped",
                    url_or_detail=f"Below min_priority={min_priority.upper()}",
                )
            )
            continue

        if not confirm:
            results.append(
                IssueCreationResult(
                    finding_id=finding_id,
                    priority=priority,
                    title=title,
                    status="dry-run",
                    url_or_detail="Pass --confirm to create this GitHub issue",
                )
            )
            continue

        cmd = ["gh", "issue", "create", "--title", title, "--body", body]
        if repo:
            cmd.extend(["--repo", repo])
        for label in labels:
            cmd.extend(["--label", label])

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError as exc:
            results.append(
                IssueCreationResult(
                    finding_id=finding_id,
                    priority=priority,
                    title=title,
                    status="error",
                    url_or_detail=str(exc),
                )
            )
            continue

        if proc.returncode == 0:
            results.append(
                IssueCreationResult(
                    finding_id=finding_id,
                    priority=priority,
                    title=title,
                    status="created",
                    url_or_detail=proc.stdout.strip(),
                )
            )
        else:
            results.append(
                IssueCreationResult(
                    finding_id=finding_id,
                    priority=priority,
                    title=title,
                    status="error",
                    url_or_detail=(proc.stderr or proc.stdout).strip(),
                )
            )

    return results
