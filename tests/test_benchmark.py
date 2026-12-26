import json
from pathlib import Path

import pytest

from luau_agent_eval import RULES
from luau_agent_eval.benchmark import CORPUS, evaluate, score, tasks

TASKS = tasks()


def test_manifest():
    assert len(TASKS) == len({t["id"] for t in TASKS}) == len({t["file"] for t in TASKS}) == 15
    assert {r for t in TASKS for r in t["expected"]} == set(RULES)
    assert all(t["prompt"] and t["requires"] and Path(t["file"]).name == t["file"] for t in TASKS)
    for variant in ("buggy", "hardened"):
        assert {p.name for p in (CORPUS / variant).glob("*.luau")} == {t["file"] for t in TASKS}


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task["id"])
def test_reference_pair(task):
    for variant in ("buggy", "hardened"):
        source = (CORPUS / variant / task["file"]).read_text(encoding="utf-8")
        result = evaluate(task, source)
        assert result["balanced"]
        assert result["rules"] == (task["expected"] if variant == "buggy" else [])
        assert result["passed"] == (variant == "hardened")


@pytest.mark.parametrize(
    "text", ["", "--!strict\n", "--!strict\nreturn 1", "--!strict\n-- " + json.dumps(TASKS)]
)
def test_no_credit_for_noop(text):
    assert not any(evaluate(task, text)["passed"] for task in TASKS)


def test_partial_submission_and_invalid_input(tmp_path):
    for task in TASKS[:2]:
        file = task["file"]
        (tmp_path / file).write_bytes((CORPUS / "hardened" / file).read_bytes())
    (tmp_path / TASKS[2]["file"]).write_bytes(b"\xff")
    (tmp_path / TASKS[3]["file"]).symlink_to(CORPUS / "hardened" / TASKS[3]["file"])
    report = score(tmp_path)
    assert (report["total"], report["passed"], report["score"]) == (15, 2, 13.33)
    assert report["tasks"][2]["error"] == "unreadable UTF-8"
    assert report["tasks"][3]["error"] == "missing regular file"


def test_no_credit_for_unbalanced_submission_or_extra_warning():
    task = TASKS[0]
    source = (CORPUS / "hardened" / task["file"]).read_text(encoding="utf-8")
    for extra in ("\nif ok then", "\nwait()"):
        assert not evaluate(task, source + extra)["passed"]
