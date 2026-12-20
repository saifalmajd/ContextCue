"""The command line and the demo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contextcue.cli import main
from contextcue.demo import SCENARIOS


def test_demo_prints_three_decisions_with_traces(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--store", "memory"]) == 0
    out = capsys.readouterr().out
    for s in SCENARIOS:
        assert s.title in out
    for chosen in ["guide_step_by_step", "acknowledge_choice", "suggest_memory_game"]:
        assert f"chosen   : {chosen}" in out
    assert "right_to_decline" in out and "pathway query results" in out
    assert "suggest_memory_game -> suggest_walk" in out


def test_demo_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--store", "memory", "--json"]) == 0
    assert capsys.readouterr().out.count('"schema_version"') == 3


def test_decide_and_explain_from_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "ctx.json"
    f.write_text(json.dumps(SCENARIOS[0].context))
    assert main(["decide", "--store", "memory", "--canonical", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["chosen"]["id"] == "guide_step_by_step"
    assert main(["explain", "--store", "memory", str(f), "reassure"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ranked"


def test_errors_are_one_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "ctx.json"
    f.write_text(json.dumps({"robot_id": "aria", "event": {"type": "user_sings"}}))
    assert main(["decide", "--store", "memory", str(f)]) == 2
    assert "unknown Event" in capsys.readouterr().err


def test_schema_and_owl_export(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schema"]) == 0
    assert "CommunicationStrategy" in json.loads(capsys.readouterr().out)["classes"]
    out = tmp_path / "c.owl"
    assert main(["export-owl", "-o", str(out), "--with-seed"]) == 0
    assert b"aria" in out.read_bytes()


@pytest.mark.neo4j
def test_seed_command(neo4j_store: object, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["seed"]) == 1  # refuses over existing data
    assert "--reset" in capsys.readouterr().err
    assert main(["seed", "--reset"]) == 0
    assert "Seeded 94 nodes" in capsys.readouterr().out
