"""Enrichment: record experiences, update state, ask what-if, explain."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contextcue import Engine, UnknownEntityError
from helpers import ctx

SAD_HELP = ctx("user_requests_help", user_emotion="sadness")


def exp(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "robot_id": "aria",
        "event_type": "user_requests_help",
        "strategy_id": "offer_help",
        "outcome": "accepted",
        "emotional_load": "positive",
        "description": "Offered to fetch the glasses; the user was glad.",
        "observed_at": "2026-11-01T10:00:00Z",
    }
    base.update(kw)
    return base


def test_recording_an_experience_feeds_the_experience_pathway(engine: Engine) -> None:
    before = engine.decide(SAD_HELP)
    assert "offer_help" not in {h.strategy for h in before.trace.pathways["experience"]}
    rec = engine.record_experience(exp())
    assert rec.created and rec.context == "daily_living" and rec.id.startswith("exp_")
    after = engine.decide(SAD_HELP)
    assert "offer_help" in {h.strategy for h in after.trace.pathways["experience"]}


def test_recording_the_same_experience_twice_is_idempotent(engine: Engine) -> None:
    first, second = engine.record_experience(exp()), engine.record_experience(exp())
    assert first.id == second.id and first.created and not second.created
    third = engine.record_experience(exp(observed_at="2026-11-02T10:00:00Z"))
    assert third.id != first.id and third.created


def test_caller_supplied_id(engine: Engine) -> None:
    assert engine.record_experience(exp(id="exp_custom")).id == "exp_custom"
    with pytest.raises(UnknownEntityError):
        engine.record_experience(exp(id="reassure"))  # an existing non-Experience id


def test_declined_experiences_do_not_feed_the_pathway(engine: Engine) -> None:
    engine.record_experience(exp(outcome="declined", emotional_load="neutral"))
    d = engine.decide(SAD_HELP)
    assert "offer_help" not in {h.strategy for h in d.trace.pathways["experience"]}


@pytest.mark.parametrize(
    ("change", "label"),
    [({"robot_id": "x"}, "Robot"), ({"event_type": "x"}, "Event"), ({"strategy_id": "x"}, "CommunicationStrategy")],
)
def test_record_experience_validates_ids(engine: Engine, change: dict[str, object], label: str) -> None:
    with pytest.raises(UnknownEntityError) as err:
        engine.record_experience(exp(**change))
    assert err.value.label == label


@pytest.mark.parametrize("change", [{"outcome": "maybe"}, {"description": ""}, {"observed_at": "yesterday"}])
def test_record_experience_validates_values(engine: Engine, change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        engine.record_experience(exp(**change))


def test_updating_the_robot_state_changes_later_decisions(engine: Engine) -> None:
    ctx_no_states = ctx("user_expresses_boredom", user_emotion="boredom")
    assert engine.decide(ctx_no_states).chosen.id == "suggest_walk"  # type: ignore[union-attr]
    res = engine.set_robot_state({"robot_id": "aria", "states": ["low_battery", "available"]})
    assert res.previous == ["available"] and res.states == ["available", "low_battery"]
    d = engine.decide(ctx_no_states)
    assert d.trace.resolved.state_source == "graph"
    assert d.trace.resolved.active_states == ["available", "low_battery"]
    assert d.chosen is not None and d.chosen.id == "suggest_reading"


def test_update_state_validates(engine: Engine) -> None:
    with pytest.raises(UnknownEntityError):
        engine.set_robot_state({"robot_id": "aria", "states": ["flying"]})
    with pytest.raises(UnknownEntityError):
        engine.set_robot_state({"robot_id": "nobody", "states": []})
    assert engine.store.get_robot("aria").states == ("available",)  # type: ignore[union-attr]


# what-if -----------------------------------------------------------------------------------


def test_what_if_compares_and_writes_nothing(engine: Engine) -> None:
    before = engine.store.counts()
    base = ctx("user_expresses_boredom", user_emotion="boredom", robot_states=["low_battery"])
    w = engine.what_if(base, {"robot_states": ["available"]})
    assert w.changed_fields == ["robot_states"]
    assert w.diff.chosen_before == "suggest_reading" and w.diff.chosen_after == "suggest_walk"
    assert w.diff.chosen_changed
    assert w.diff.no_longer_excluded == ["suggest_gardening", "suggest_walk"]
    assert w.baseline.to_json() == engine.decide(base).to_json()
    assert engine.store.counts() == before


def test_what_if_decline(engine: Engine) -> None:
    w = engine.what_if(ctx("user_expresses_boredom", user_emotion="boredom"), {"declined_activities": ["walk"]})
    assert w.diff.newly_excluded == ["suggest_walk"]
    assert w.diff.chosen_after != "suggest_walk"


def test_what_if_with_no_change(engine: Engine) -> None:
    w = engine.what_if(SAD_HELP, {})
    assert not w.diff.chosen_changed and w.changed_fields == []


# explain -----------------------------------------------------------------------------------


def test_explain_chosen_ranked_excluded_and_absent(engine: Engine) -> None:
    chosen = engine.explain(SAD_HELP, "guide_step_by_step")
    assert chosen.status == "chosen" and chosen.rank == 1 and chosen.hits
    ranked = engine.explain(SAD_HELP, "reassure")
    assert ranked.status == "ranked" and ranked.rank == 2 and "behind guide_step_by_step" in ranked.summary
    excluded = engine.explain(SAD_HELP, "offer_comforting_gesture")
    assert excluded.status == "excluded" and excluded.firings[0].rule == "missing_capability"
    absent = engine.explain(SAD_HELP, "remind_medication")
    assert absent.status == "not_a_candidate" and absent.hits == [] and "No pathway" in absent.summary


def test_explain_unknown_strategy(engine: Engine) -> None:
    with pytest.raises(UnknownEntityError):
        engine.explain(SAD_HELP, "dance")
