"""Active interests from the context, and the interest presets of the interface (the nature example)."""

from __future__ import annotations

import pytest

from contextcue import Engine, MemoryStore
from contextcue.agent.demo import scripted_llm
from contextcue.store.base import GraphStore, UnknownEntityError
from contextcue.ui.session import (
    INTEREST_PRESETS,
    Services,
    apply_interests,
    interests_rows,
    manual_turn,
    new_session,
    preset_interests,
)

SAD_AND_BORED = {"robot_id": "aria", "event": {"type": "user_expresses_boredom"}, "user_emotion": "sadness"}
NATURE = ["interest_gardening", "interest_walking"]


def test_store_follows_the_given_interests(store: GraphStore) -> None:
    stored = {h.interest for h in store.query_interest_pathway("aria")}
    assert "interest_choir" not in stored  # inactive in the graph
    given = store.query_interest_pathway("aria", ["interest_choir", "interest_walking"])
    assert {h.interest for h in given} == {"interest_choir", "interest_walking"}
    assert store.query_interest_pathway("aria", []) == []


def test_without_the_field_nothing_changes(store: GraphStore) -> None:
    engine = Engine(store)
    plain = engine.decide(SAD_AND_BORED)
    assert plain.trace.resolved.interest_source == "graph"
    assert plain.chosen is not None and plain.chosen.id == "suggest_video_call_family"


def test_nature_interests_change_the_choice_and_the_trace_says_why(store: GraphStore) -> None:
    engine = Engine(store)
    nature = engine.decide({**SAD_AND_BORED, "active_interests": NATURE})
    assert nature.chosen is not None and nature.chosen.id == "suggest_gardening"
    resolved = nature.trace.resolved
    assert resolved.interest_source == "context" and resolved.triggering_interests == NATURE
    assert "interest" in nature.chosen.pathways
    call = next(c for c in nature.alternatives if c.id == "suggest_video_call_family")
    assert "interest" not in call.pathways  # the family interest is off in this preset


def test_interests_do_not_override_safety(store: GraphStore) -> None:
    # Low battery: the walk is excluded and gardening loses its interest boost to the state limits.
    engine = Engine(store)
    d = engine.decide({**SAD_AND_BORED, "active_interests": NATURE, "robot_states": ["low_battery"]})
    walk = next(c for c in d.alternatives if c.id == "suggest_walk")
    assert walk.verdict == "excluded"
    assert d.chosen is not None and d.chosen.id != "suggest_walk"


def test_unknown_interests_are_refused(store: GraphStore) -> None:
    with pytest.raises(UnknownEntityError):
        Engine(store).decide({**SAD_AND_BORED, "active_interests": ["interest_skydiving"]})


def test_what_if_can_change_the_interests() -> None:
    engine = Engine(MemoryStore.from_seed())
    w = engine.what_if(SAD_AND_BORED, {"active_interests": NATURE})
    assert w.changed_fields == ["active_interests"]
    assert w.diff.chosen_before == "suggest_video_call_family" and w.diff.chosen_after == "suggest_gardening"


def test_decisions_with_interests_are_deterministic() -> None:
    a = Engine(MemoryStore.from_seed()).decide({**SAD_AND_BORED, "active_interests": list(reversed(NATURE))})
    b = Engine(MemoryStore.from_seed()).decide({**SAD_AND_BORED, "active_interests": NATURE})
    assert a.to_json() == b.to_json()


# --------------------------------------------------------------------------- presets in the session


def _services() -> Services:
    llm = scripted_llm()
    return Services(engine=Engine(MemoryStore.from_seed()), llm_factory=lambda m: llm)


def test_presets_name_known_interests() -> None:
    assert preset_interests("nature") == NATURE
    assert "interest_choir" not in preset_interests("graph")
    for preset in INTEREST_PRESETS:
        assert set(preset_interests(preset)) <= {h for p in INTEREST_PRESETS for h in preset_interests(p)} | set(
            preset_interests("graph")
        )
    with pytest.raises(ValueError):
        preset_interests("mountains")


def test_nature_preset_changes_the_robots_response_in_the_session() -> None:
    services = _services()
    session = new_session(services)
    before, _ = manual_turn(services, session, "user_expresses_boredom", None, "sadness", _no_frame())
    apply_interests(session, "nature", preset_interests("nature"))
    after, _ = manual_turn(services, session, "user_expresses_boredom", None, "sadness", _no_frame())
    assert before.strategy is not None and before.strategy.id == "suggest_video_call_family"
    assert after.strategy is not None and after.strategy.id == "suggest_gardening"
    assert {row[0] for row in interests_rows(services, session, "en")} == {"Gardening", "Short walks"}


def test_an_edited_preset_is_kept_and_an_unedited_graph_preset_follows_the_graph() -> None:
    session = new_session(_services())
    apply_interests(session, "nature", [*NATURE, "interest_choir"])
    assert session.interests == ["interest_choir", *NATURE] and session.preset == "nature"
    apply_interests(session, "graph", preset_interests("graph"))
    assert session.interests is None
    with pytest.raises(ValueError):
        apply_interests(session, "nature", ["interest_skydiving"])


def _no_frame():  # type: ignore[no-untyped-def]
    from contextcue.agent import AppraisalFrame

    return AppraisalFrame.model_validate({})
