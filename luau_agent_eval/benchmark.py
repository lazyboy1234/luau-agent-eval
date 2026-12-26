"""A deterministic *static* proxy for agent output. Never execute submissions."""

from __future__ import annotations

import json
from pathlib import Path

from .analyzer import Audit
from .syntax import Syntax

# setuptools maps the repository's top-level corpus into the wheel.
CORPUS = Path(__file__).with_name("benchmarks")
if not CORPUS.is_dir():
    CORPUS = Path(__file__).resolve().parents[1] / "benchmarks"


def tasks() -> list[dict]:
    return json.loads((CORPUS / "tasks.json").read_text(encoding="utf-8"))


def evaluate(task: dict, source: str) -> dict:
    """Require task-specific code tokens in addition to an audit with no findings."""
    s = Syntax(source)
    missing = []
    for choices in task["requires"]:
        if not any(
            s.words[i : i + len(pattern)] == pattern
            for choice in choices
            for pattern in [choice.split()]
            for i in s.positions[pattern[0]]
        ):
            missing.append(" or ".join(choices))
    ids = sorted({f.rule_id for f in Audit(s, task["file"]).run()})
    return {
        "id": task["id"],
        "file": task["file"],
        "passed": not missing and not ids and s.balanced,
        "rules": ids,
        "missing": missing,
        "balanced": s.balanced,
    }


def score(directory: Path) -> dict:
    if not directory.is_dir():
        raise ValueError("expected a benchmark submissions directory")
    results = []
    for task in tasks():
        path = directory / task["file"]
        if not path.is_file() or path.is_symlink():
            results.append(
                {
                    "id": task["id"],
                    "file": task["file"],
                    "passed": False,
                    "error": "missing regular file",
                }
            )
            continue
        try:
            source = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            results.append(
                {
                    "id": task["id"],
                    "file": task["file"],
                    "passed": False,
                    "error": "unreadable UTF-8",
                }
            )
        else:
            results.append(evaluate(task, source))
    passed = sum(r["passed"] for r in results)
    return {
        "passed": passed,
        "total": len(results),
        "score": round(100 * passed / len(results), 2),
        "tasks": results,
    }


def display(report: dict) -> str:
    lines = []
    for row in report["tasks"]:
        reasons = []
        if "error" in row:
            reasons.append(row["error"])
        else:
            reasons.extend(row["rules"])
            reasons.extend("missing " + item for item in row["missing"])
            if not row["balanced"]:
                reasons.append("unbalanced syntax")
        label = "PASS" if row["passed"] else "FAIL"
        lines.append(f"{label}  {row['id']}" + (": " + ", ".join(reasons) if reasons else ""))
    lines.append("{passed}/{total} tasks passed ({score:g}%)".format(**report))
    return "\n".join(lines) + "\n"
