# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Typed data models for codebase scanning and audit reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class ScanThresholds:
    """Configurable LOC thresholds for files and functions."""

    file_warn_loc: int = 800
    file_critical_loc: int = 1500
    function_warn_loc: int = 80
    function_critical_loc: int = 150


@dataclass(slots=True)
class FileMetric:
    """Line-count and classification metric for a single file."""

    path: str
    loc: int
    language: str
    monolith_level: str  # "ok" | "warn" | "critical"


@dataclass(slots=True)
class FunctionMetric:
    """Span and LOC metric for a detected function or method."""

    path: str
    symbol: str
    start_line: int
    end_line: int
    loc: int
    language: str


@dataclass(slots=True)
class ToolCheck:
    """Result of executing an existing test runner or linter."""

    tool: str
    status: str  # "pass" | "fail" | "skipped"
    summary: str


@dataclass(slots=True)
class GovernanceInfo:
    """Detected architecture and repository governance files."""

    adrs: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    contributing: str | None = None
    readmes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ScanContext:
    """Deterministic read-only codebase scan output."""

    repo_root: str
    scanned_at: str
    thresholds: ScanThresholds
    summary: dict[str, int]
    governance: GovernanceInfo
    tooling: dict[str, Any]
    source_files_by_loc: list[FileMetric]
    test_files_by_loc: list[FileMetric]
    longest_functions: list[FunctionMetric]

    def to_dict(self) -> dict[str, Any]:
        """Serialize context to a JSON-compatible dictionary."""
        return asdict(self)
