"""The interface: session logic without a browser, and the Gradio page builds."""

from __future__ import annotations

from typing import Any

import pytest

from contextcue import Engine, MemoryStore
from contextcue.agent import ScriptedLLM
from contextcue.agent.demo import scripted_llm
from contextcue.ui.i18n import STRINGS, t
from contextcue.ui.session import (
    NO_EFFECT,
    Services,
    apply_profile,
    build_frame,
    chat_turn,
    comparison_markdown,
    experiences_rows,
    graph_states,
    interests_rows,
    manual_turn,
    new_session,
    record_feedback,
    save_states,
    trace_markdown,
)


def _services(llm: Any = None) -> Services:
    factory = (lambda model: llm) if llm is not None else None
    return Services(engine=Engine(MemoryStore.from_seed()), llm_factory=factory, default_model="m")


def test_both_languages_have_the_same_keys() -> None:
    assert set(STRINGS["en"]) == set(STRINGS["it"])
    assert t("it", "send") == "Invia" and t("xx", "send") == "Send"
    assert "abc" in t("en", "msg_recorded", id="abc", outcome="accepted", load="positive")


def test_chat_turn_and_trace() -> None:
    services = _services(scripted_llm())
    s = new_session(services)
    assert s.use_llm
    turn = chat_turn(services, s, "My daughter just called, she can't come on Sunday anymore.")
    assert s.last_turn is turn and turn.strategy is not None
    md_en, md_it = trace_markdown(turn, "en"), trace_markdown(turn, "it")
    assert "OCC appraisal" in md_en and "Valutazione OCC" in md_it
    assert "suggest_video_call_family" in md_en and "offer_comforting_gesture" in md_en


def test_manual_turn_without_llm_and_comparison() -> None:
    services = _services()
    s = new_session(services)
    assert not s.use_llm
    effects = [(NO_EFFECT, "moderate")] * len(s.config.goals)
    effects[0] = ("hinders", "strong")  # goal_well_being
    frame = build_frame(
        s.config, effects, "future", "medium", "bad", "moderate", "user", [], ["user_cares_for_health"], "slight"
    )
    turn, baseline = manual_turn(services, s, "user_missed_medication", "medication", "apprehension", frame)
    assert turn.robot_emotion_source == "occ_appraisal" and baseline.robot_emotion_source == "graph_elicits"
    assert turn.appraisal is not None and turn.appraisal.dominant is not None
    assert turn.appraisal.dominant.type == "fear"
    md = comparison_markdown(turn, baseline, "en")
    assert "`fear`" in md and "`apprehension`" in md


def test_feedback_records_once_per_session_turn() -> None:
    services = _services(scripted_llm())
    s = new_session(services)
    assert "no turn" in record_feedback(services, s, "accepted", "positive", "en")
    chat_turn(services, s, "My daughter just called, she can't come on Sunday anymore.")
    msg = record_feedback(services, s, "accepted", "positive", "en")
    assert msg.startswith("Recorded") and len(experiences_rows(s)) == 1
    assert "already" in record_feedback(services, s, "accepted", "positive", "en")


def test_profile_changes_the_session_only() -> None:
    services = _services()
    s, other = new_session(services), new_session(services)
    apply_profile(
        services,
        s,
        ["low", "high", "high"],
        [["be_kind", "Always kind."], ["", ""]],
        "Italian",
        5,
        True,
        "",
        ["low_battery"],
    )
    assert s.config.goal_priorities["goal_well_being"] == "low"
    assert [x.id for x in s.config.standards] == ["be_kind"]
    assert s.config.language == "Italian" and s.config.shortlist_size == 5
    assert s.use_llm is False  # no LLM available
    assert s.states == ["low_battery"]
    assert other.config.goal_priorities["goal_well_being"] == "high"
    with pytest.raises(ValueError):
        apply_profile(services, s, ["low", "high", "high"], [["Bad Id", "x"]], "English", 3, False, "", [])


def test_states_override_and_save() -> None:
    services = _services()
    s = new_session(services)
    apply_profile(services, s, ["high", "high", "medium"], [], "English", 3, False, "", ["low_battery"])
    frame = build_frame(
        s.config, [(NO_EFFECT, "moderate")] * 3, "current", "high", "neutral", "moderate", "user", [], [], "moderate"
    )
    turn, _ = manual_turn(services, s, "user_expresses_boredom", None, "boredom", frame)
    excluded = {c.id for c in turn.decision.alternatives if c.verdict == "excluded"}
    assert "suggest_walk" in excluded
    assert "low_battery" in save_states(services, s, ["low_battery"], "en")
    assert graph_states(services, s) == ["low_battery"] and s.states is None


def test_interests_rows() -> None:
    services = _services()
    rows = interests_rows(services, new_session(services))
    assert rows and all(len(r) == 2 for r in rows)


def test_gradio_app_builds() -> None:
    pytest.importorskip("gradio")
    from contextcue.ui.app import Labels, build_app

    services = _services(ScriptedLLM(lambda *a: {}))
    demo = build_app(services)
    assert demo is not None
    labels = Labels()
    assert labels.updates("it") == []
