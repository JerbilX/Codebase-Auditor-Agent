# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Read-only deterministic repository scanner for codebase metrics and governance."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .models import (
    FileMetric,
    FunctionMetric,
    GovernanceInfo,
    ScanContext,
    ScanThresholds,
    ToolCheck,
)

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "dist",
    "build",
    "target",
}

EXTENSION_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".lua": "lua",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "c_like",
    ".kt": "c_like",
    ".c": "c_like",
    ".h": "c_like",
    ".cpp": "c_like",
    ".hpp": "c_like",
    ".cs": "c_like",
    ".rb": "ruby",
    ".sh": "shell",
    ".bash": "shell",
}

_BRACE_FUNC_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?"
    r"(?:function\s+(?P<js_fn>[A-Za-z_]\w*)|"
    r"(?:const|let|var)\s+(?P<js_var>[A-Za-z_]\w*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>|"
    r"func\s+(?:\([^)]*\)\s*)?(?P<go_fn>[A-Za-z_]\w*)|"
    r"(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(?P<rs_fn>[A-Za-z_]\w*)|"
    r"(?:(?:public|private|protected|static|async|override|virtual|final)\s+)*"
    r"(?P<method>[A-Za-z_]\w*)\s*\([^;]*\)\s*(?::\s*[\w<>\[\]| &]+)?\s*\{)"
)

_LUA_FUNC_RE = re.compile(
    r"^\s*(?:local\s+)?function\s+(?P<name>[A-Za-z_][\w.:]*)\s*\(|"
    r"^\s*(?:local\s+)?(?P<assign>[A-Za-z_][\w.]*)\s*=\s*function\s*\("
)
_LUA_BLOCK_OPEN_RE = re.compile(
    r"\b(?:if\b.*\bthen|for\b.*\bdo|while\b.*\bdo|function\s*(?:\(|[A-Za-z_]))\b"
)
_LUA_END_RE = re.compile(r"\bend\b")


def _classify_monolith(loc: int, thresholds: ScanThresholds) -> str:
    if loc >= thresholds.file_critical_loc:
        return "critical"
    if loc >= thresholds.file_warn_loc:
        return "warn"
    return "ok"


def _is_test_file(rel_path: str) -> bool:
    path_obj = Path(rel_path)
    parts_lower = {p.lower() for p in path_obj.parts[:-1]}
    if parts_lower & {"tests", "test", "__tests__", "spec", "specs"}:
        return True
    name = path_obj.name.lower()
    stem = path_obj.stem.lower()
    return (
        name.startswith("test_")
        or stem.endswith("_test")
        or ".test." in name
        or ".spec." in name
    )


def _list_repo_files(repo_root: Path) -> list[str]:
    """List repository files respecting .gitignore when git is available."""
    if (repo_root / ".git").exists() and shutil.which("git"):
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            files = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            return sorted(set(files))

    collected: list[str] = []
    for root, dirs, filenames in os.walk(repo_root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
        for filename in sorted(filenames):
            full = Path(root) / filename
            collected.append(full.relative_to(repo_root).as_posix())
    return collected


def _extract_python_functions(rel_path: str, content: str) -> list[FunctionMetric]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []

    metrics: list[FunctionMetric] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_lineno = getattr(node, "end_lineno", None)
            if end_lineno is None:
                continue
            loc = end_lineno - node.lineno + 1
            metrics.append(
                FunctionMetric(
                    path=rel_path,
                    symbol=node.name,
                    start_line=node.lineno,
                    end_line=end_lineno,
                    loc=loc,
                    language="python",
                )
            )
    return metrics


def _extract_lua_functions(rel_path: str, lines: list[str]) -> list[FunctionMetric]:
    metrics: list[FunctionMetric] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.lstrip()
        if stripped.startswith("--"):
            i += 1
            continue
        match = _LUA_FUNC_RE.match(line)
        if not match:
            i += 1
            continue

        symbol = match.group("name") or match.group("assign") or "<anonymous>"
        start_line = i + 1
        depth = 1
        j = i + 1
        while j < n and depth > 0:
            cur = lines[j]
            cur_stripped = cur.lstrip()
            if not cur_stripped.startswith("--"):
                code_only = cur.split("--", 1)[0]
                depth += len(_LUA_BLOCK_OPEN_RE.findall(code_only))
                depth -= len(_LUA_END_RE.findall(code_only))
            j += 1

        end_line = j if depth == 0 else start_line
        if end_line > start_line:
            metrics.append(
                FunctionMetric(
                    path=rel_path,
                    symbol=symbol,
                    start_line=start_line,
                    end_line=end_line,
                    loc=end_line - start_line + 1,
                    language="lua",
                )
            )
        i += 1
    return metrics


def _extract_brace_functions(
    rel_path: str, lines: list[str], language: str
) -> list[FunctionMetric]:
    metrics: list[FunctionMetric] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.lstrip()
        if stripped.startswith(("//", "/*", "*")):
            i += 1
            continue
        match = _BRACE_FUNC_RE.match(line)
        if not match or "{" not in line:
            i += 1
            continue

        symbol = (
            match.group("js_fn")
            or match.group("js_var")
            or match.group("go_fn")
            or match.group("rs_fn")
            or match.group("method")
            or "<anonymous>"
        )
        if symbol in {"if", "for", "while", "switch", "catch", "else"}:
            i += 1
            continue

        start_line = i + 1
        depth = line.count("{") - line.count("}")
        j = i + 1
        while j < n and depth > 0:
            depth += lines[j].count("{") - lines[j].count("}")
            j += 1

        end_line = j if depth <= 0 else start_line
        if end_line > start_line:
            metrics.append(
                FunctionMetric(
                    path=rel_path,
                    symbol=symbol,
                    start_line=start_line,
                    end_line=end_line,
                    loc=end_line - start_line + 1,
                    language=language,
                )
            )
        i += 1
    return metrics


def _extract_functions(rel_path: str, content: str, language: str) -> list[FunctionMetric]:
    if language == "python":
        return _extract_python_functions(rel_path, content)
    lines = content.splitlines()
    if language == "lua":
        return _extract_lua_functions(rel_path, lines)
    if language in {"javascript", "typescript", "go", "rust", "c_like"}:
        return _extract_brace_functions(rel_path, lines, language)
    return []


def _collect_governance(files: list[str]) -> GovernanceInfo:
    adrs = [f for f in files if f.startswith("docs/adr/") and f.endswith(".md")]
    rules = [f for f in files if f.startswith(".agents/rules/")]
    contributing = "CONTRIBUTING.md" if "CONTRIBUTING.md" in files else None
    readmes = [f for f in files if Path(f).name.upper().startswith("README")]
    return GovernanceInfo(
        adrs=sorted(adrs),
        rules=sorted(rules),
        contributing=contributing,
        readmes=sorted(readmes),
    )


def _detect_runners(repo_root: Path, files: list[str]) -> list[str]:
    runners: list[str] = []
    has_py = any(f.endswith(".py") for f in files)
    has_tests_dir = any(f.startswith("tests/") for f in files)
    if has_py and (repo_root / "pyproject.toml").exists():
        text = (repo_root / "pyproject.toml").read_text(encoding="utf-8", errors="replace")
        if "pytest" in text and shutil.which("pytest"):
            runners.append("pytest")
        if "ruff" in text and shutil.which("ruff"):
            runners.append("ruff")
    if has_py and has_tests_dir and "pytest" not in runners:
        runners.append("unittest")
    if (repo_root / "package.json").exists():
        try:
            pkg = json.loads((repo_root / "package.json").read_text(encoding="utf-8"))
            if isinstance(pkg.get("scripts"), dict) and "test" in pkg["scripts"]:
                runners.append("npm-test")
        except (OSError, json.JSONDecodeError):
            pass
    if (repo_root / "Cargo.toml").exists() and shutil.which("cargo"):
        runners.append("cargo-test")
    if (repo_root / "go.mod").exists() and shutil.which("go"):
        runners.append("go-test")
    return runners


def _run_tool_checks(repo_root: Path, runners: list[str]) -> list[ToolCheck]:
    commands: dict[str, list[str]] = {
        "pytest": ["pytest", "-q"],
        "unittest": ["python3", "-m", "unittest", "discover", "-s", "tests"],
        "ruff": ["ruff", "check", "."],
        "npm-test": ["npm", "test", "--silent"],
        "cargo-test": ["cargo", "test", "--quiet"],
        "go-test": ["go", "test", "./..."],
    }
    results: list[ToolCheck] = []
    for runner in runners:
        cmd = commands.get(runner)
        if not cmd:
            continue
        env: dict[str, str] | None = None
        if runner == "unittest":
            src_dir = repo_root / "src"
            if src_dir.is_dir():
                env = os.environ.copy()
                existing_pythonpath = env.get("PYTHONPATH")
                env["PYTHONPATH"] = (
                    f"{src_dir}{os.pathsep}{existing_pythonpath}"
                    if existing_pythonpath
                    else str(src_dir)
                )
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
            output = [line for line in combined.splitlines() if line.strip()]
            summary = output[-1][:200] if output else f"exit={proc.returncode}"
            results.append(
                ToolCheck(
                    tool=runner,
                    status="pass" if proc.returncode == 0 else "fail",
                    summary=summary,
                )
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append(ToolCheck(tool=runner, status="skipped", summary=str(exc)))
    return results


def scan_repository(
    repo_path: str | Path,
    thresholds: ScanThresholds | None = None,
    run_checks: bool = False,
    top_functions: int = 25,
) -> ScanContext:
    """Scan a local repository in strictly read-only mode and return metrics."""
    repo_root = Path(repo_path).resolve()
    if not repo_root.is_dir():
        raise FileNotFoundError(f"Repository path does not exist: {repo_root}")

    active_thresholds = thresholds or ScanThresholds()
    all_files = _list_repo_files(repo_root)
    governance = _collect_governance(all_files)

    source_metrics: list[FileMetric] = []
    test_metrics: list[FileMetric] = []
    all_functions: list[FunctionMetric] = []
    total_loc = 0

    for rel_path in all_files:
        ext = Path(rel_path).suffix.lower()
        language = EXTENSION_LANGUAGE.get(ext)
        if not language:
            continue

        full_path = repo_root / rel_path
        if not full_path.is_file():
            continue

        content = full_path.read_text(encoding="utf-8", errors="replace")
        loc = len(content.splitlines())
        total_loc += loc
        metric = FileMetric(
            path=rel_path,
            loc=loc,
            language=language,
            monolith_level=_classify_monolith(loc, active_thresholds),
        )
        if _is_test_file(rel_path):
            test_metrics.append(metric)
        else:
            source_metrics.append(metric)
            all_functions.extend(_extract_functions(rel_path, content, language))

    source_metrics.sort(key=lambda m: (-m.loc, m.path))
    test_metrics.sort(key=lambda m: (-m.loc, m.path))
    all_functions.sort(key=lambda f: (-f.loc, f.path, f.start_line))

    monolith_count = sum(1 for m in source_metrics if m.monolith_level != "ok")
    long_fn_count = sum(
        1 for f in all_functions if f.loc >= active_thresholds.function_warn_loc
    )

    runners = _detect_runners(repo_root, all_files)
    checks = _run_tool_checks(repo_root, runners) if run_checks else []

    return ScanContext(
        repo_root=str(repo_root),
        scanned_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        thresholds=active_thresholds,
        summary={
            "total_files": len(source_metrics) + len(test_metrics),
            "source_files": len(source_metrics),
            "test_files": len(test_metrics),
            "total_loc": total_loc,
            "monolith_files_count": monolith_count,
            "long_functions_count": long_fn_count,
        },
        governance=governance,
        tooling={
            "detected_runners": runners,
            "checks": [
                {"tool": c.tool, "status": c.status, "summary": c.summary} for c in checks
            ],
        },
        source_files_by_loc=source_metrics,
        test_files_by_loc=test_metrics,
        longest_functions=all_functions[:top_functions],
    )
