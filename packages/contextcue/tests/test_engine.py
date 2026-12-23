"""decide(): the three scenarios, the trace, ordering, judge hook, errors."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contextcue import Candidate, Context, Engine, JudgeVerdict, UnknownEntityError, decide
from contextcue.engine import ORDERING_KEYS
from helpers import ctx

SAD_HELP = ctx("user_requests_help", user_emotion="sadness")
DECLINE = ctx("user_declines_activity", target_activity="gardening", user_emotion="annoyance")
LOW_BATTERY = ctx("user_expresses_boredom", user_emotion="boredom", robot_states=["low_battery"])


def test_scenario_sad_user_asks_for_help(engine: Engine) -> None:
    d = engine.decide(SAD_HELP)
    assert d.status == "selected"
    assert d.chosen is not None and d.chosen.id == "guide_step_by_step"
    assert d.chosen.pathways == ["emotion", "experience"]
    assert d.chosen.concerned_goals_served == ["goal_autonomy", "goal_well_being"]
    assert d.robot_emotion is not None and d.robot_emotion.id == "apprehension"
    assert d.robot_emotion.source == "appraisal"
    assert d.caution_flags == []


def test_scenario_decline_is_respected(engine: Engine) -> None:
    d = engine.decide(DECLINE)
    assert d.chosen is not None and d.chosen.id == "acknowledge_choice"
    excluded = {c.id: [f.rule for f in c.exclusions] for c in d.alternatives if c.verdict == "excluded"}
    assert excluded == {"suggest_gardening": ["right_to_decline"], "insist_on_activity": ["maladaptive"]}


def test_scenario_low_battery(engine: Engine) -> None:
    d = engine.decide(LOW_BATTERY)
    # The memory game ties with reading on pathways, but the user declined it in a past leisure
    # experience (exp_010), so reading comes first.
    assert d.chosen is not None and d.chosen.id == "suggest_reading"
    game = next(r for r in d.trace.ordering.ranked if r.strategy == "suggest_memory_game")
    assert game.past_declines == 1 and game.support == game.pathway_count - 1
    assert d.trace.resolved.state_source == "context"


def test_trace_records_inputs_queries_and_ordering(engine: Engine) -> None:
    d = engine.decide(SAD_HELP)
    t = d.trace
    assert t.inputs == Context.model_validate(SAD_HELP)
    assert set(t.pathways) == {"emotion", "interest", "experience"}
    assert t.union == sorted({h.strategy for hits in t.pathways.values() for h in hits})
    assert [e.strategy for e in t.feasibility] == t.union
    assert t.ordering.keys == ORDERING_KEYS
    assert [r.rank for r in t.ordering.ranked] == list(range(1, len(t.ordering.ranked) + 1))
    assert t.ordering.ranked[0].strategy == d.chosen.id  # type: ignore[union-attr]
    hit = next(h for h in t.pathways["experience"] if h.strategy == "guide_step_by_step")
    assert [e.type for e in hit.path] == ["HAS_EXPERIENCE", "OF_EVENT", "USED_STRATEGY"]
    assert hit.evidence == {"context": "daily_living", "outcome": "accepted"}
    robot_hit = next(h for h in t.pathways["emotion"] if h.via == "robot_emotion")
    assert robot_hit.path[0].type == "ELICITS"


def test_alternatives_hold_every_other_candidate(engine: Engine) -> None:
    d = engine.decide(SAD_HELP)
    ids = [c.id for c in d.alternatives]
    assert d.chosen is not None and d.chosen.id not in ids
    assert sorted([*ids, d.chosen.id]) == d.trace.union
    ranked = [c for c in d.alternatives if c.rank is not None]
    assert [c.rank for c in ranked] == list(range(2, len(ranked) + 2))
    assert all(c.verdict == "excluded" for c in d.alternatives[len(ranked) :])


def test_cautioned_strategies_rank_after_clean_ones(engine: Engine) -> None:
    d = engine.decide(LOW_BATTERY)
    severities = [r.caution_severity for r in d.trace.ordering.ranked]
    assert severities == sorted(severities)
    music = next(c for c in d.alternatives if c.id == "suggest_music")
    assert music.verdict == "caution" and music.rank is not None


def test_chosen_caution_flags_are_surfaced(engine: Engine) -> None:
    # Low battery and no display: reading and the memory game are excluded, and the
    # only candidates left all carry a caution. The mildest (partial) one wins.
    d = engine.decide(
        ctx(
            "user_expresses_boredom",
            user_emotion="boredom",
            robot_states=["display_unavailable", "low_battery"],
            user_preferences=[
                {"strategy_kind": "acknowledgement", "strength": "avoid"},
                {"strategy_kind": "encouragement", "strength": "avoid"},
            ],
        )
    )
    assert d.chosen is not None and d.chosen.id == "suggest_music"
    assert d.chosen.verdict == "caution"
    assert d.caution_flags == d.chosen.cautions
    assert [(f.rule, f.level) for f in d.caution_flags] == [("state_limit", "partial")]
    assert "caution: robot state low_battery" in d.summary


def test_no_feasible_strategy(engine: Engine) -> None:
    kinds = [
        "encouragement",
        "reminder",
        "reassurance",
        "suggestion",
        "help_offer",
        "companionship",
        "acknowledgement",
        "check_in",
    ]
    d = engine.decide({**SAD_HELP, "user_preferences": [{"strategy_kind": k, "strength": "avoid"} for k in kinds]})
    assert d.status == "no_feasible_strategy"
    assert d.chosen is None and d.caution_flags == []
    assert all(c.verdict == "excluded" for c in d.alternatives)
    assert "no suggestion" in d.summary


def test_explicit_robot_emotion_overrides_appraisal(engine: Engine) -> None:
    d = engine.decide({**SAD_HELP, "robot_emotion": "joy"})
    assert d.robot_emotion is not None and d.robot_emotion.source == "context"
    hits = [h for h in d.trace.pathways["emotion"] if h.via == "robot_emotion"]
    assert {h.strategy for h in hits} == {"praise_effort", "encourage_small_step"}
    assert all(h.path[0].type != "ELICITS" for h in hits)


def test_event_context_override_changes_the_experience_pathway(engine: Engine) -> None:
    d = engine.decide({**SAD_HELP, "event": {"type": "user_requests_help", "context": "health"}})
    assert d.trace.resolved.event.context_source == "context"
    assert {h.strategy for h in d.trace.pathways["experience"]} == {"remind_medication"}


def test_without_user_emotion(engine: Engine) -> None:
    d = engine.decide(ctx("user_missed_medication"))
    assert d.trace.resolved.user_emotion is None
    assert {h.via for h in d.trace.pathways["emotion"]} == {"robot_emotion"}


# judge hook ---------------------------------------------------------------------------


def test_judge_can_veto_in_rank_order(engine: Engine) -> None:
    seen: list[str] = []

    def judge(context: Context, cand: Candidate) -> JudgeVerdict:
        seen.append(cand.id)
        return JudgeVerdict(strategy=cand.id, approved=cand.id != "guide_step_by_step", note="test")

    d = engine.decide(SAD_HELP, judge=judge)
    assert seen == ["guide_step_by_step", "reassure"]
    assert d.chosen is not None and d.chosen.id == "reassure"
    assert d.trace.judge is not None and [v.approved for v in d.trace.judge] == [False, True]


def test_judge_may_return_a_bool(engine: Engine) -> None:
    d = engine.decide(SAD_HELP, judge=lambda c, cand: True)
    assert d.chosen is not None and d.chosen.id == "guide_step_by_step"


def test_judge_vetoing_everything(engine: Engine) -> None:
    d = engine.decide(SAD_HELP, judge=lambda c, cand: False)
    assert d.status == "all_vetoed" and d.chosen is None
    assert len(d.trace.judge or []) == len(d.trace.ordering.ranked)


def test_judge_must_answer_for_the_candidate_it_was_given(engine: Engine) -> None:
    with pytest.raises(ValueError, match="judge answered"):
        engine.decide(SAD_HELP, judge=lambda c, cand: JudgeVerdict(strategy="other", approved=True))


# errors ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "label"),
    [
        ({"robot_id": "nobody"}, "Robot"),
        ({"event": {"type": "user_sings"}}, "Event"),
        ({"user_emotion": "melancholy"}, "Emotion"),
        ({"robot_emotion": "melancholy"}, "Emotion"),
        ({"robot_states": ["overheating"]}, "RobotState"),
    ],
)
def test_unknown_entities_are_rejected(engine: Engine, change: dict[str, object], label: str) -> None:
    with pytest.raises(UnknownEntityError) as err:
        engine.decide({**SAD_HELP, **change})
    assert err.value.label == label


@pytest.mark.parametrize(
    "change",
    [
        {"declined_activities": ["skydiving"]},
        {"event": {"type": "user_requests_help", "context": "space"}},
        {"user_emotion": "Sadness!"},
        {"surprise_field": 1},
        {"user_preferences": [{"activity": "walk", "strength": "hate"}]},
    ],
)
def test_out_of_domain_values_are_rejected(engine: Engine, change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        engine.decide({**SAD_HELP, **change})


def test_module_level_decide_uses_the_seed() -> None:
    d = decide(SAD_HELP)
    assert d.chosen is not None and d.chosen.id == "guide_step_by_step"


# ranking keys added after the first review: past declines, the event's activity, direct emotion links


def test_each_past_decline_cancels_one_pathway(engine: Engine) -> None:
    visit = ctx("family_visit_cancelled", user_emotion="sadness", robot_emotion="sadness")
    first = engine.decide(visit)
    assert first.chosen is not None and first.chosen.id == "suggest_video_call_family"
    for n in (1, 2):
        engine.record_experience(
            {
                "robot_id": "aria",
                "event_type": "family_visit_cancelled",
                "strategy_id": "suggest_video_call_family",
                "outcome": "declined",
                "emotional_load": "negative",
                "description": f"The user did not want a video call ({n}).",
            }
        )
    d = engine.decide(visit)
    call = next(r for r in d.trace.ordering.ranked if r.strategy == "suggest_video_call_family")
    assert call.past_declines == 2 and call.support == call.pathway_count - 2
    assert d.chosen is not None and d.chosen.id != "suggest_video_call_family"  # the robot adapts
    assert call.rank > 1


def test_declines_only_count_in_the_same_context(engine: Engine) -> None:
    engine.record_experience(
        {
            "robot_id": "aria",
            "event_type": "user_expresses_boredom",
            "strategy_id": "suggest_video_call_family",
            "outcome": "declined",
            "emotional_load": "neutral",
            "description": "No call when bored.",
        }
    )
    d = engine.decide(ctx("family_visit_cancelled", user_emotion="sadness"))
    call = next(r for r in d.trace.ordering.ranked if r.strategy == "suggest_video_call_family")
    assert call.past_declines == 0


def test_a_strategy_on_the_events_activity_comes_first(engine: Engine) -> None:
    d = engine.decide(
        ctx("user_missed_medication", target_activity="medication", user_emotion="apprehension", robot_emotion="fear")
    )
    assert d.chosen is not None and d.chosen.id == "remind_medication"
    assert d.trace.ordering.ranked[0].targets_event_activity


def test_direct_emotion_links_break_ties_on_pathways(engine: Engine) -> None:
    d = engine.decide(ctx("robot_failed_commitment", user_emotion="annoyance", robot_emotion="remorse"))
    first, second = d.trace.ordering.ranked[:2]
    assert first.strategy == "apologize_and_repair" and first.direct_emotion_links == 2
    assert first.support == second.support and second.direct_emotion_links < 2
