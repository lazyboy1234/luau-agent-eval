"""Deterministic, source-free reports for terminals, editors and GitHub code scanning."""

from __future__ import annotations

import json
from html import escape
from urllib.parse import quote

from . import __version__
from .rules import RULES, Finding

LEVELS = {"note": 1, "warning": 2, "error": 3, "never": 4}
_SCHEMA = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
)
_REPO = "https://github.com/lazyboy1234/luau-agent-eval"


def summary(findings: list[Finding], files: int) -> dict[str, int]:
    return {
        "files": files,
        "findings": len(findings),
        **{
            level: sum(f.severity == level for f in findings)
            for level in ("error", "warning", "note")
        },
    }


def json_report(findings: list[Finding], files: int) -> dict:
    return {
        "version": __version__,
        "summary": summary(findings, files),
        "findings": [
            {
                "rule_id": f.rule_id,
                "severity": f.severity,
                "category": f.rule.category,
                "path": f.path,
                "line": f.line,
                "column": f.column,
                "message": f.message,
                "fix": f.rule.fix,
            }
            for f in findings
        ],
    }


def sarif(findings: list[Finding]) -> dict:
    # Keep descriptor indices stable even if a scan returns no findings.
    indices = {code: index for index, code in enumerate(RULES)}
    descriptors = [
        {
            "id": rule.id,
            "shortDescription": {"text": rule.title},
            "fullDescription": {"text": rule.fix},
            "help": {"text": rule.fix},
            "defaultConfiguration": {"level": rule.severity},
            "properties": {"tags": [rule.category]},
        }
        for rule in RULES.values()
    ]
    results = [
        {
            "ruleId": f.rule_id,
            "ruleIndex": indices[f.rule_id],
            "level": f.severity,
            "message": {"text": f.message},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": quote(f.path, safe="/")},
                        "region": {"startLine": f.line, "startColumn": f.column},
                    }
                }
            ],
        }
        for f in findings
    ]
    driver = {
        "name": "luau-agent-eval",
        "semanticVersion": __version__,
        "informationUri": _REPO,
        "rules": descriptors,
    }
    return {
        "$schema": _SCHEMA,
        "version": "2.1.0",
        "runs": [
            {"tool": {"driver": driver}, "columnKind": "unicodeCodePoints", "results": results}
        ],
    }


def _printable(value: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def _cell(value: str) -> str:
    text = escape(_printable(value))
    for char in "\\|`[]*_!":
        text = text.replace(char, "\\" + char)
    return text


def render(findings: list[Finding], files: int, fmt: str, *, color: bool = False) -> str:
    if fmt in {"sarif", "json"}:
        data = sarif(findings) if fmt == "sarif" else json_report(findings, files)
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    counts = summary(findings, files)
    footer = " | ".join(
        f"{counts[key]} {key.rstrip('s')}{'' if counts[key] == 1 else 's'}"
        for key in ("files", "error", "warning", "note")
    )
    if fmt == "markdown":
        rows = ["## Luau audit", "", footer]
        if findings:
            rows.extend(
                ["", "| Location | Level | Rule | Finding | Fix |", "|---|---|---|---|---|"]
            )
            for f in findings:
                rows.append(
                    f"| {_cell(f.path)}:{f.line}:{f.column} | {f.severity} | {f.rule_id} | "
                    f"{_cell(f.message)} | {_cell(f.rule.fix)} |"
                )
        return "\n".join(rows) + "\n"
    colors = {"error": "31", "warning": "33", "note": "36"}
    lines = []
    for f in findings:
        label = f"{f.severity.upper():7} {f.rule_id}"
        if color:
            label = f"\033[1;{colors[f.severity]}m{label}\033[0m"
        lines.append(f"{_printable(f.path)}:{f.line}:{f.column}  {label}  {f.message}")
        lines.append(f"  fix: {f.rule.fix}")
    return "\n".join([*lines, footer]) + "\n"
