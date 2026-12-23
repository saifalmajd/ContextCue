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
    explanation_text,
    graph_states,
    interests_rows,
    manual_turn,
    new_session,
    record_feedback,
    save_states,
    summary_markdown,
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
    assert "Suggest a video call" in md_en and "Proporre una videochiamata" in md_it
    assert "Gesto di conforto" in md_it and "il robot non ha: gesture" in md_it
    summary = summary_markdown(turn, "it")
    assert "tristezza" in summary and "scelta dal motore" in summary and "Escluse" in summary
    assert "Perché è prima: è sostenuta da più ragionamenti (3 percorsi contro 2)." in md_it
    assert "Seconda nella classifica: Proporre la musica" in md_it
    for n in (1, 2):
        services.engine.record_experience(
            {
                "robot_id": "aria",
                "event_type": "family_visit_cancelled",
                "strategy_id": "suggest_video_call_family",
                "outcome": "declined",
                "emotional_load": "negative",
                "description": f"No call ({n}).",
            }
        )
    again = chat_turn(services, s, "My daughter just called, she can't come on Sunday anymore.")
    assert again.strategy is not None and again.strategy.id == "suggest_music"
    assert "l'utente l'ha già rifiutata in questo contesto (2 volte)" in trace_markdown(again, "it")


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
    md = comparison_markdown(turn, baseline, "it")
    assert "paura" in md and "apprensione" in md
    expl = explanation_text(turn, "it")
    assert expl.startswith("Ho valutato la situazione come paura") and "Benessere" in expl
    assert "in modo forte" in expl


def test_feedback_records_once_per_session_turn() -> None:
    services = _services(scripted_llm())
    s = new_session(services)
    assert "no turn" in record_feedback(services, s, "accepted", "positive", "en")
    chat_turn(services, s, "My daughter just called, she can't come on Sunday anymore.")
    msg = record_feedback(services, s, "accepted", "positive", "en")
    assert msg.startswith("Saved") and len(experiences_rows(s, "it")) == 1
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
        True,
        "",
        ["low_battery"],
    )
    assert s.config.goal_priorities["goal_well_being"] == "low"
    assert [x.id for x in s.config.standards] == ["be_kind"]
    assert s.config.standards[0].applies_to == "any"
    other2 = new_session(services)
    apply_profile(
        services, other2, ["high", "high", "medium"], [["robot_respects_user", "y"]], "English", False, "", []
    )
    assert other2.config.standards[0].applies_to == "robot"  # kept when the description is edited
    assert s.config.language == "Italian"
    assert s.use_llm is False  # no LLM available
    assert s.states == ["low_battery"]
    assert other.config.goal_priorities["goal_well_being"] == "high"
    with pytest.raises(ValueError):
        apply_profile(services, s, ["low", "high", "high"], [["Bad Id", "x"]], "English", False, "", [])


def test_states_override_and_save() -> None:
    services = _services()
    s = new_session(services)
    apply_profile(services, s, ["high", "high", "medium"], [], "English", False, "", ["low_battery"])
    frame = build_frame(
        s.config, [(NO_EFFECT, "moderate")] * 3, "current", "high", "neutral", "moderate", "user", [], [], "moderate"
    )
    turn, _ = manual_turn(services, s, "user_expresses_boredom", None, "boredom", frame)
    excluded = {c.id for c in turn.decision.alternatives if c.verdict == "excluded"}
    assert "suggest_walk" in excluded
    assert "low_battery" in save_states(services, s, ["low_battery"], "en")
    assert graph_states(services, s) == ["low_battery"] and s.states is None


def test_italian_demo_sentences_get_italian_replies() -> None:
    services = _services(scripted_llm())
    s = new_session(services)
    s.config = s.config.model_copy(update={"language": "Italian"})
    turn = chat_turn(services, s, "Ha appena chiamato mia figlia, domenica non può più venire.")
    assert turn.reply.startswith("Mi dispiace") and turn.selection is not None
    assert turn.selection.strategy == "suggest_video_call_family"


def test_names_and_reasons() -> None:
    from contextcue.models import NodeRef, RuleFiring
    from contextcue.ui.names import because, name, reason

    assert name("emotion", "pensiveness", "it") == "malinconia"
    assert name("standard", "my_custom", "it", "My custom") == "My custom"
    assert name("event", "unknown_event", "en") == "unknown event"
    f = RuleFiring(
        rule="state_limit",
        effect="exclude",
        level="complete",
        source=NodeRef(label="RobotState", id="low_battery"),
        detail="x",
    )
    assert reason(f, "it") == "stato «Batteria scarica» (blocco totale)"
    assert because("the event is strongly bad for the user", "it") == "l'evento è negativo per l'utente, in modo forte"
    assert because("admiration and joy together", "it") == "ammirazione e gioia insieme"


def test_interests_rows() -> None:
    services = _services()
    rows = interests_rows(services, new_session(services), "it")
    assert rows and all(len(r) == 2 for r in rows)


def test_gradio_app_builds() -> None:
    pytest.importorskip("gradio")
    from contextcue.ui.app import Labels, build_app

    services = _services(ScriptedLLM(lambda *a: {}))
    demo = build_app(services)
    assert demo is not None
    labels = Labels()
    assert labels.updates("it") == []


def test_provider_outage_message() -> None:
    pytest.importorskip("gradio")
    from contextcue.agent import LLMUnavailableError
    from contextcue.ui.app import _error_message

    assert "sovraccarico" in _error_message(LLMUnavailableError("busy", "503"), "it")
    assert "limit" in _error_message(LLMUnavailableError("quota", "429"), "en")
    assert _error_message(ValueError("x"), "en") == "Error: x"
