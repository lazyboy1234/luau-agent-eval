"""Command-line entry point: scan, sarif and bench."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import __version__, analyze
from .benchmark import CORPUS, display, score
from .report import LEVELS, render

_SKIP = {".git", ".hg", ".svn", ".venv", "node_modules", "__pycache__"}
_EXT = {".lua", ".luau"}


def _label(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def _raise(error: OSError) -> None:
    raise error


def discover(paths: list[Path]) -> dict[str, Path]:
    """Prefer repository-relative paths. Never serialize an absolute local path."""
    files: dict[str, Path] = {}
    for item in paths:
        if item.is_symlink():
            raise ValueError(f"not following symlink: {item.name}")
        root = item.resolve(strict=True)
        base = Path.cwd()
        if not root.is_relative_to(base):
            base = root if root.is_dir() else root.parent
        if root.is_dir():
            candidates = []
            for directory, dirs, names in os.walk(root, onerror=_raise):
                dirs[:] = sorted(set(dirs) - _SKIP)
                for name in names:
                    file = Path(directory) / name
                    if file.suffix.lower() in _EXT and not file.is_symlink() and file.is_file():
                        candidates.append(file)
        elif root.is_file() and root.suffix.lower() in _EXT:
            candidates = [root]
        else:
            raise ValueError(f"expected a .lua or .luau file: {root.name}")
        for file in candidates:
            label = _label(file, base)
            if label in files and files[label] != file:
                raise ValueError(f"ambiguous path {label}; scan from the common parent")
            files[label] = file
    if not files:
        raise ValueError("no .lua or .luau files found")
    return dict(sorted(files.items()))


def _write(text: str, output: Path | None) -> None:
    if output is None or str(output) == "-":
        sys.stdout.write(text)
        return
    if (
        output.suffix.lower() in _EXT
        or output.is_symlink()
        or (output.exists() and not output.is_file())
    ):
        raise ValueError("refusing to overwrite source, symlink or special file")
    # Replace complete reports only. A failed scan must not truncate a previous report.
    with NamedTemporaryFile(dir=output.parent, delete=False, mode="w", encoding="utf-8") as temp:
        try:
            temp.write(text)
            temp.close()
            os.replace(temp.name, output)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="luau-eval", description="Audit Roblox Luau without running it."
    )
    cli.add_argument("--version", action="version", version=__version__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("scan", "sarif"):
        scan = commands.add_parser(
            name, help="audit files" if name == "scan" else "emit SARIF 2.1.0"
        )
        scan.add_argument("paths", type=Path, nargs="+", help="Luau files or source directories")
        scan.add_argument("-o", "--output", type=Path, help="report file (default: stdout)")
        scan.add_argument(
            "--fail-on",
            choices=LEVELS,
            default="error" if name == "scan" else "never",
            help="minimum level for exit 1 (scan: error, sarif: never)",
        )
        if name == "scan":
            scan.add_argument(
                "-f", "--format", choices=["text", "json", "markdown", "sarif"], default="text"
            )
        else:
            scan.set_defaults(format="sarif")
    bench = commands.add_parser("bench", help="score the 15-task suite")
    source = bench.add_mutually_exclusive_group()
    source.add_argument("--submissions", type=Path, help="directory with one file per task")
    source.add_argument("--reference", choices=["buggy", "hardened"], default="hardened")
    bench.add_argument("-f", "--format", choices=["text", "json"], default="text")
    bench.add_argument("-o", "--output", type=Path)
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "bench":
            report = score(args.submissions or CORPUS / args.reference)
            _write(
                json.dumps(report, indent=2) + "\n" if args.format == "json" else display(report),
                args.output,
            )
            return int(report["passed"] < report["total"])
        files = discover(args.paths)
        findings = [
            finding
            for label, file in files.items()
            for finding in analyze(file.read_text(encoding="utf-8-sig"), label)
        ]
        color = args.output is None and sys.stdout.isatty() and "NO_COLOR" not in os.environ
        _write(render(findings, len(files), args.format, color=color), args.output)
        return int(any(LEVELS[f.severity] >= LEVELS[args.fail_on] for f in findings))
    except (OSError, ValueError) as exc:
        message = exc.strerror if isinstance(exc, OSError) else str(exc)
        print(f"luau-eval: {message}", file=sys.stderr)
        return 2
