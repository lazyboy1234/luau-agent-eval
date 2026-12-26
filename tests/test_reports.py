import json
from pathlib import Path
from urllib.parse import unquote

import pytest
from jsonschema import Draft4Validator

from luau_agent_eval import RULES, analyze
from luau_agent_eval.benchmark import CORPUS
from luau_agent_eval.report import render, sarif

SCHEMA = json.loads(
    (Path(__file__).parent / "schema" / "sarif-schema-2.1.0.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("variant", ["buggy", "hardened"])
def test_sarif_against_oasis_schema(variant):
    Draft4Validator.check_schema(SCHEMA)
    files = sorted((CORPUS / variant).glob("*.luau"))
    hits = [hit for file in files for hit in analyze(file.read_text(encoding="utf-8"), file.name)]
    document = json.loads(render(hits, len(files), "sarif"))
    Draft4Validator(SCHEMA).validate(document)
    assert document["version"] == "2.1.0"
    run = document["runs"][0]
    assert run["columnKind"] == "unicodeCodePoints"
    descriptors = run["tool"]["driver"]["rules"]
    assert [descriptor["id"] for descriptor in descriptors] == list(RULES)
    assert len(run["results"]) == len(hits)
    for hit, result in zip(hits, run["results"], strict=True):
        assert result["ruleId"] == descriptors[result["ruleIndex"]]["id"] == hit.rule_id
        loc = result["locations"][0]["physicalLocation"]
        assert unquote(loc["artifactLocation"]["uri"]) == hit.path
        assert loc["region"] == {"startLine": hit.line, "startColumn": hit.column}
        assert result["level"] == hit.severity


def test_sarif_location_and_redaction():
    path = "src/A #1/🪙.luau"
    report = sarif(analyze('--!strict\nloadstring("do not echo")', path))
    assert "do not echo" not in json.dumps(report)
    [hit] = report["runs"][0]["results"]
    uri = hit["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "src/A%20%231/%F0%9F%AA%99.luau"


def test_text_escapes_control_characters():
    hits = analyze("wait()", "a\033[2J\n.luau")
    text = render(hits, 1, "text")
    assert "\033" not in text and "1 file | 0 errors | 1 warning | 1 note" in text
    assert "\033[1;" in render(hits, 1, "text", color=True)


def test_markdown_escapes_filenames():
    hits = analyze("wait()", "a|<img>![a](b)\n.luau")
    markdown = render(hits, 1, "markdown")
    assert "<img>" not in markdown and "![a]" not in markdown
    assert "a\\|&lt;img&gt;" in markdown
    assert markdown.count("PERF001") == 1
    assert "Location" not in render([], 1, "markdown")
