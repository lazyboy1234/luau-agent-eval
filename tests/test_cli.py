import json
import subprocess
import sys
from pathlib import Path

import pytest

from luau_agent_eval.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_module_entry():
    result = subprocess.run(
        [sys.executable, "-m", "luau_agent_eval", "scan", "benchmarks/buggy/claim.server.luau"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1 and not result.stderr
    assert result.stdout.startswith("benchmarks/buggy/claim.server.luau:3:7  ERROR   SEC001")
    assert result.stdout.endswith("1 file | 1 error | 2 warnings | 0 notes\n")


def test_directory_scan(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    src = Path("src")
    src.mkdir()
    (src / "b.luau").write_text("wait()")
    (src / "a.lua").write_text("--!strict\nrequire(0)")
    (src / "x.txt").write_text("wait()")
    (src / "link.luau").symlink_to("a.lua")
    (src / "node_modules").mkdir()
    (src / "node_modules" / "ignore.luau").write_text("wait()")
    assert main(["scan", "src", "src/b.luau", "-f", "json"]) == 1
    output = capsys.readouterr().out
    assert str(tmp_path) not in output
    data = json.loads(output)
    assert data["summary"] == {"files": 2, "findings": 3, "error": 1, "warning": 1, "note": 1}
    assert [f["path"] for f in data["findings"]] == ["src/a.lua", "src/b.luau", "src/b.luau"]
    assert [f["rule_id"] for f in data["findings"]] == ["SEC003", "PERF001", "TYPE001"]
    assert main(["scan", "src", "--format", "json"]) == 1
    assert capsys.readouterr().out == output


@pytest.mark.parametrize(
    ("threshold", "exit_code"), [("error", 0), ("warning", 1), ("note", 1), ("never", 0)]
)
def test_threshold(tmp_path, threshold, exit_code, capsys):
    sample = tmp_path / "test.luau"
    sample.write_text("--!strict\nwait()")
    assert main(["scan", str(sample), "--fail-on", threshold]) == exit_code
    assert capsys.readouterr().out.startswith("test.luau:2:1")


@pytest.mark.parametrize("fmt", ["text", "markdown", "json", "sarif"])
def test_report_to_file(tmp_path, fmt, capsys):
    output = tmp_path / "report"
    assert main(["scan", str(ROOT / "benchmarks/hardened"), "-f", fmt, "-o", str(output)]) == 0
    assert not capsys.readouterr().out
    text = output.read_text()
    if fmt == "json":
        assert json.loads(text)["findings"] == []
    elif fmt == "sarif":
        assert json.loads(text)["runs"][0]["results"] == []
    else:
        assert "15 files | 0 errors" in text


def test_sarif_command(tmp_path, capsys):
    source = tmp_path / "file.lua"
    source.write_text("require(0)")
    assert main(["sarif", str(source)]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["runs"][0]["results"]
    assert main(["scan", str(source), "-f", "sarif"]) == 1
    assert capsys.readouterr().out == output
    assert main(["sarif", str(source), "--fail-on", "error"]) == 1


def test_invalid_inputs(tmp_path, capsys):
    output = tmp_path / "existing.json"
    output.write_text("original")
    bad = tmp_path / "wrong.lua"
    for source in (tmp_path, bad, output):
        assert main(["scan", str(source), "-o", str(output)]) == 2
        assert capsys.readouterr().err.startswith("luau-eval:")
    bad.write_bytes(b"\xff")
    assert main(["scan", str(bad), "-o", str(output)]) == 2
    assert output.read_text() == "original"
    assert main(["bench", "--submissions", str(bad)]) == 2


def test_refuse_source_and_symlink_outputs(tmp_path):
    source = tmp_path / "file.luau"
    source.write_text("wait()")
    link = tmp_path / "link"
    link.symlink_to(source)
    for target in (source, link, tmp_path):
        assert main(["scan", str(source), "-o", str(target)]) == 2
        assert source.read_text() == "wait()"


def test_bench_command(tmp_path, capsys):
    assert main(["bench"]) == 0
    assert "15/15 tasks passed (100%)" in capsys.readouterr().out
    assert main(["bench", "--reference", "buggy", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["score"] == 0 and len(report["tasks"]) == 15
    assert main(["bench", "--submissions", str(tmp_path)]) == 1
    assert "0/15 tasks passed (0%)" in capsys.readouterr().out


def test_argument_errors():
    with pytest.raises(SystemExit, match="2"):
        main(["scan", "-f", "bogus"])
