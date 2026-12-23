"""The agent layer: OCC appraisal rules, the LLM steps and their fallbacks.

No test needs a network or a key: a scripted LLM plays the model.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from contextcue import Engine, MemoryStore
from contextcue.agent import (
    OCC_TO_PLUTCHIK,
    Agent,
    AgentConfig,
    AppraisalFrame,
    LLMOutputError,
    ScriptedLLM,
    appraise,
)
from contextcue.agent.appraisal import DEFAULT_STANDARDS, TIE_ORDER, level
from contextcue.agent.cli import main as agent_main
from contextcue.agent.demo import SCENARIOS
from contextcue.agent.steps import Extraction

GOALS = {"goal_well_being": "high", "goal_autonomy": "high", "goal_social_engagement": "medium"}


def _appraise(**frame: Any) -> Any:
    return appraise(AppraisalFrame.model_validate(frame), GOALS, DEFAULT_STANDARDS)


def _types(result: Any) -> list[str]:
    return [e.type for e in result.emotions]


# --------------------------------------------------------------------------- appraisal rules


def test_every_occ_emotion_maps_to_graph_emotions() -> None:
    emotions = set(AgentConfig.from_seed().emotions)
    assert set(OCC_TO_PLUTCHIK) == set(TIE_ORDER)
    for occ, plutchik in OCC_TO_PLUTCHIK.items():
        assert set(plutchik) <= emotions, occ


def test_levels() -> None:
    assert [level(1.0), level(1.99), level(2.0), level(2.99), level(3.0)] == ["low", "low", "medium", "medium", "high"]


def test_current_consequences_give_joy_and_distress() -> None:
    r = _appraise(goal_effects=[{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}])
    assert _types(r) == ["distress"]
    assert r.dominant.intensity == "high" and r.robot_emotion == "grief"
    r = _appraise(goal_effects=[{"goal": "goal_autonomy", "effect": "promotes", "degree": "slight"}])
    assert r.robot_emotion == "serenity"


def test_goal_priority_scales_intensity() -> None:
    high = _appraise(goal_effects=[{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}])
    medium = _appraise(goal_effects=[{"goal": "goal_social_engagement", "effect": "hinders", "degree": "strong"}])
    assert high.dominant.score > medium.dominant.score
    assert (high.dominant.intensity, medium.dominant.intensity) == ("high", "medium")


def test_prospects_give_hope_and_fear_scaled_by_likelihood() -> None:
    effects = [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}]
    likely = _appraise(goal_effects=effects, prospect="future", likelihood="high")
    unlikely = _appraise(goal_effects=effects, prospect="future", likelihood="low")
    assert _types(likely) == ["fear"] and likely.robot_emotion == "terror"
    assert unlikely.dominant.score == pytest.approx(1.5) and unlikely.robot_emotion == "apprehension"
    hope = _appraise(
        goal_effects=[{"goal": "goal_autonomy", "effect": "promotes", "degree": "moderate"}], prospect="future"
    )
    assert _types(hope) == ["hope"]


def test_fortunes_of_the_user() -> None:
    assert _types(_appraise(user_fortune="bad")) == ["pity"]
    assert _types(_appraise(user_fortune="good", user_fortune_degree="slight")) == ["happy_for"]
    assert _types(_appraise(user_fortune="neutral")) == []


def test_attribution_depends_on_the_agent() -> None:
    user_praise = [{"standard": "respect_user_autonomy", "verdict": "upholds"}]
    user_blame = [{"standard": "user_cares_for_health", "verdict": "violates"}]
    robot_praise = [{"standard": "robot_keeps_commitments", "verdict": "upholds"}]
    robot_blame = [{"standard": "robot_keeps_commitments", "verdict": "violates"}]
    assert _types(_appraise(agent="user", standards=user_praise)) == ["admiration"]
    assert _types(_appraise(agent="robot", standards=robot_praise)) == ["pride"]
    assert _types(_appraise(agent="user", standards=user_blame)) == ["reproach"]
    assert _types(_appraise(agent="robot", standards=robot_blame)) == ["shame"]
    nobody = _appraise(agent="environment", standards=user_praise)
    assert _types(nobody) == [] and "no agent" in nobody.notes[0]


@pytest.mark.parametrize(
    ("agent", "verdict", "effect", "compound"),
    [
        ("user", "upholds", "promotes", "gratitude"),
        ("user", "violates", "hinders", "anger"),
        ("robot", "upholds", "promotes", "gratification"),
        ("robot", "violates", "hinders", "remorse"),
    ],
)
def test_compounds(agent: str, verdict: str, effect: str, compound: str) -> None:
    r = _appraise(
        agent=agent,
        standards=[
            {"standard": "robot_keeps_commitments" if agent == "robot" else "user_cares_for_health", "verdict": verdict}
        ],
        goal_effects=[{"goal": "goal_well_being", "effect": effect}],
    )
    assert r.dominant.type == compound  # ties go to the compound, which contains its parts


def test_unknown_ids_are_ignored_and_noted() -> None:
    r = _appraise(
        agent="user",
        goal_effects=[{"goal": "goal_world_peace", "effect": "promotes"}],
        standards=[{"standard": "made_up", "verdict": "upholds"}],
    )
    assert r.emotions == [] and r.robot_emotion is None and len(r.notes) == 2


def test_appraisal_is_deterministic() -> None:
    frame = {
        "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
        "user_fortune": "bad",
        "agent": "user",
        "standards": [{"standard": "user_cares_for_health", "verdict": "violates", "degree": "slight"}],
    }
    assert _appraise(**frame) == _appraise(**frame)


# --------------------------------------------------------------------------- pipeline


@pytest.fixture
def engine() -> Engine:
    return Engine(MemoryStore.from_seed())


EXTRACTION = {
    "event_type": "family_visit_cancelled",
    "user_emotion": "sadness",
    "appraisal": {
        "goal_effects": [{"goal": "goal_social_engagement", "effect": "hinders", "degree": "strong"}],
        "user_fortune": "bad",
        "user_fortune_degree": "strong",
    },
    "reading": "The visit was cancelled and the user is sad.",
}


def _llm(extraction: Any = EXTRACTION, narration: Any = None) -> ScriptedLLM:
    answers = {
        "extract": extraction,
        "narrate": narration or {"reply": "I am here with you.", "explanation": "You were sad, so I stayed."},
    }

    def handler(task: str, system: str, prompt: str) -> Any:
        a = answers[task]
        return a.pop(0) if isinstance(a, list) else a

    return ScriptedLLM(handler)


def test_structured_turn_without_llm_matches_the_engine(engine: Engine) -> None:
    turn = Agent(engine).decide({"type": "user_requests_help"}, user_emotion="sadness")
    plain = engine.decide({"robot_id": "aria", "event": {"type": "user_requests_help"}, "user_emotion": "sadness"})
    assert turn.robot_emotion_source == "graph_elicits"
    assert turn.strategy is not None and plain.chosen is not None
    assert turn.strategy.id == plain.chosen.id
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.reply == turn.strategy.description and turn.explanation  # template fallbacks


def test_appraisal_sets_the_robot_emotion_in_the_context(engine: Engine) -> None:
    turn = Agent(engine).decide(
        {"type": "user_missed_medication"},
        {"goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}], "prospect": "future"},
    )
    assert turn.robot_emotion_source == "occ_appraisal"
    assert turn.context.robot_emotion == "terror"
    assert turn.decision.robot_emotion is not None and turn.decision.robot_emotion.source == "context"


def test_full_turn_with_llm(engine: Engine) -> None:
    llm = _llm()
    turn = Agent(engine, llm).respond("My daughter cannot come on Sunday.")
    assert [c[0] for c in llm.calls] == ["extract", "narrate"]  # the LLM reads and speaks; it never chooses
    assert turn.context.event.type == "family_visit_cancelled"
    assert turn.appraisal is not None and turn.appraisal.dominant is not None
    assert turn.appraisal.dominant.type == "pity"
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.decision.chosen is not None and turn.strategy == turn.decision.chosen
    assert turn.strategy.id == "suggest_video_call_family"
    assert turn.reply == "I am here with you."
    assert [e.task for e in turn.exchanges] == ["extract", "narrate"]


def test_invalid_extraction_is_retried_once(engine: Engine) -> None:
    bad = {**EXTRACTION, "event_type": "user_wins_lottery"}
    llm = _llm(extraction=[bad, EXTRACTION])
    turn = Agent(engine, llm).respond("text")
    assert [e.attempt for e in turn.exchanges if e.task == "extract"] == [1, 2]
    assert "user_wins_lottery" in turn.exchanges[1].prompt


def test_extraction_failing_twice_raises(engine: Engine) -> None:
    llm = _llm(extraction=["not json", {**EXTRACTION, "user_emotion": "happiness"}])
    with pytest.raises(LLMOutputError):
        Agent(engine, llm).respond("text")


def test_the_strategy_is_always_the_engines_first(engine: Engine) -> None:
    turn = Agent(engine, _llm()).respond("text")
    first = turn.decision.trace.ordering.ranked[0].strategy
    assert turn.strategy is not None and turn.strategy.id == first and turn.strategy.verdict != "excluded"
    assert turn.selection is not None and turn.selection.runner_up == turn.decision.trace.ordering.ranked[1].strategy
    assert turn.selection.rationale.startswith(first)
    assert any(f.startswith("Why it came first:") for f in turn.facts)


def test_no_prompt_asks_the_llm_to_choose() -> None:
    import contextcue.agent.steps as steps

    assert not hasattr(steps, "choose_and_say") and not hasattr(steps, "LLMChoice")
    prompts = [v for k, v in vars(steps).items() if k.endswith("_SYSTEM") and isinstance(v, str)]
    assert prompts and not any("Choose the one" in p or "candidates" in p for p in prompts)


def test_bad_narration_falls_back_to_templates(engine: Engine) -> None:
    llm = _llm(narration="no json at all")
    turn = Agent(engine, llm).respond("text")
    assert turn.strategy is not None and turn.reply == turn.strategy.description
    assert turn.explanation.startswith("Event:")


def test_explanation_facts_name_the_appraisal_and_exclusions(engine: Engine) -> None:
    turn = Agent(engine, _llm()).respond("text")
    joined = " ".join(turn.facts)
    assert "pity" in joined and "offer_comforting_gesture" in joined and "change_subject" not in joined


def test_respond_needs_an_llm(engine: Engine) -> None:
    with pytest.raises(ValueError):
        Agent(engine).respond("hello")


def test_feedback_records_an_experience(engine: Engine) -> None:
    agent = Agent(engine, _llm())
    turn = agent.respond("My daughter cannot come on Sunday.")
    recorded = agent.feedback(turn, "accepted", "positive")
    assert recorded is not None and recorded.created and recorded.strategy_id == "suggest_video_call_family"
    again = engine.decide(turn.context)
    assert any(h.evidence.get("outcome") == "accepted" for h in again.trace.pathways["experience"])


def test_cli_demo_runs_offline(capsys: pytest.CaptureFixture[str]) -> None:
    assert agent_main(["--store", "memory", "demo"]) == 0
    out = capsys.readouterr().out
    for s in SCENARIOS:  # the scripted LLM only reads and speaks: each choice is the engine's
        assert f"chosen         : {s.choice} (by the engine)" in out


def test_gemini_client_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("google.genai")
    from contextcue.agent import GeminiClient

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError):
        GeminiClient()


def test_extraction_prompt_lists_the_goals_each_event_concerns() -> None:
    from contextcue.agent.steps import _extract_prompt

    cfg = AgentConfig.from_seed()
    loneliness = next(e for e in cfg.events if e.id == "user_expresses_loneliness")
    assert loneliness.concerns == ["goal_social_engagement", "goal_well_being"]
    prompt = _extract_prompt(cfg, "My daughter has not called for days.", [])
    assert '"concerns"' in prompt and "goal_social_engagement" in prompt


class _ProviderError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"{code} error")
        self.code = code


def test_provider_errors_are_retried_then_reported() -> None:
    from contextcue.agent.llm import LLMUnavailableError, call_with_retries

    waits: list[float] = []
    answers: list[Any] = [_ProviderError(503), _ProviderError(503), "ok"]

    def flaky() -> str:
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return str(a)

    assert call_with_retries(flaky, delays=(1, 2, 3), sleep=waits.append) == "ok"
    assert waits == [1, 2]

    def always(code: int) -> Any:
        def fn() -> str:
            raise _ProviderError(code)

        return fn

    with pytest.raises(LLMUnavailableError) as info:
        call_with_retries(always(429), delays=(0, 0), sleep=lambda s: None)
    assert info.value.kind == "quota"
    with pytest.raises(LLMUnavailableError) as info:
        call_with_retries(always(503), delays=(0,), sleep=lambda s: None)
    assert info.value.kind == "busy"
    with pytest.raises(_ProviderError):  # a bad request is not retried
        call_with_retries(always(400), delays=(0, 0), sleep=lambda s: pytest.fail("no wait"))


def test_reply_follows_the_users_language() -> None:
    from contextcue.agent.steps import _NARRATE_SYSTEM

    assert "language of 'user_said'" in _NARRATE_SYSTEM


def test_robot_mistake_leads_to_an_apology(engine: Engine) -> None:
    # The OCC appraisal of a robot's broken commitment gives remorse, which motivates the apology.
    turn = Agent(engine).decide(
        {"type": "robot_failed_commitment"},
        {
            "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
            "agent": "robot",
            "standards": [{"standard": "robot_keeps_commitments", "verdict": "violates", "degree": "strong"}],
        },
        user_emotion="anger",
    )
    assert turn.appraisal is not None and turn.appraisal.dominant is not None
    assert turn.appraisal.dominant.type == "remorse" and turn.context.robot_emotion == "remorse"
    # Remorse MOTIVATES the apology and the apology MANAGES the user's anger, both with no hop: it comes first.
    assert turn.strategy is not None and turn.strategy.id == "apologize_and_repair"
    first = turn.decision.trace.ordering.ranked[0]
    assert first.direct_emotion_links == 2


def test_graph_elicits_remorse_for_a_robot_mistake(engine: Engine) -> None:
    d = engine.decide({"robot_id": "aria", "event": {"type": "robot_failed_commitment"}})
    assert d.robot_emotion is not None and d.robot_emotion.id == "remorse"
    assert d.chosen is not None and d.chosen.id == "apologize_and_repair"


def test_every_occ_emotion_motivates_something_or_is_managed(engine: Engine) -> None:
    # The Plutchik emotions the appraisal can produce should all reach at least one strategy.
    produced = {e for triple in OCC_TO_PLUTCHIK.values() for e in triple}
    reached = set()
    for emo in produced:
        d = engine.decide({"robot_id": "aria", "event": {"type": "user_requests_help"}, "robot_emotion": emo})
        if any(h.via == "robot_emotion" for h in d.trace.pathways["emotion"]):
            reached.add(emo)
    assert produced <= reached, produced - reached


def _mock_client(responses: list[Any], **kw: Any) -> Any:
    httpx = pytest.importorskip("httpx")
    from contextcue.agent import OpenAICompatibleClient

    seen: list[dict[str, Any]] = []

    def handle(request: Any) -> Any:
        seen.append(json.loads(request.content))
        status, body = responses.pop(0)
        return httpx.Response(status, json=body)

    client = OpenAICompatibleClient(
        "https://example.test/v1",
        "m",
        "key",
        name="test:m",
        transport=httpx.MockTransport(handle),
        sleep=lambda s: None,
        **kw,
    )
    return client, seen


def _ok(text: str) -> tuple[int, dict[str, Any]]:
    return 200, {"choices": [{"message": {"content": text}}]}


def test_openai_compatible_client_sends_json_mode_and_retries() -> None:
    client, seen = _mock_client([(503, {"error": "busy"}), _ok('{"a": 1}')])
    assert client.generate("extract", "sys", "hello", json_mode=True) == '{"a": 1}'
    assert seen[0]["response_format"] == {"type": "json_object"}
    assert seen[0]["messages"][0] == {"role": "system", "content": "sys"} and len(seen) == 2


def test_fallback_moves_to_the_next_provider() -> None:
    from contextcue.agent import FallbackLLM, LLMUnavailableError

    busy, _ = _mock_client([(503, {})] * 2, retry_delays=(0,))
    quota, _ = _mock_client([(429, {})] * 2, retry_delays=(0,))
    good, _ = _mock_client([_ok("fine")])
    chain = FallbackLLM([busy, good])
    assert chain.generate("narrate", "s", "p", json_mode=False) == "fine"
    assert chain.last_provider == "test:m" and "→" in chain.name
    with pytest.raises(LLMUnavailableError):
        FallbackLLM([quota]).generate("narrate", "s", "p", json_mode=False)


def test_llm_from_env_builds_the_chain() -> None:
    pytest.importorskip("httpx")
    from contextcue.agent import FallbackLLM, OpenAICompatibleClient
    from contextcue.agent.llm import llm_from_env

    assert llm_from_env(env={}) is None
    single = llm_from_env(env={"GROQ_API_KEY": "k"})
    assert isinstance(single, OpenAICompatibleClient) and single.name == "groq:openai/gpt-oss-120b"
    local = llm_from_env(env={"CONTEXTCUE_LLM": "groq,ollama", "GROQ_API_KEY": "k"})
    assert isinstance(local, FallbackLLM) and [c.name.split(":")[0] for c in local.clients] == ["groq", "ollama"]
    with pytest.raises(ValueError):
        llm_from_env(env={"CONTEXTCUE_LLM": "chatgpt"})


def test_thinking_blocks_are_removed() -> None:
    from contextcue.agent.llm import _strip_fences

    raw = '<think>\nThe user forgot the pill...\n</think>\n```json\n{"strategy": "x"}\n```'
    assert _strip_fences(raw) == '{"strategy": "x"}'


def test_qwen3_runs_without_thinking() -> None:
    client, _ = _mock_client([_ok("{}")])
    assert client.no_think is False  # model "m"
    from contextcue.agent import OpenAICompatibleClient

    httpx = pytest.importorskip("httpx")
    bodies: list[Any] = []

    def handle(request: Any) -> Any:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    qwen = OpenAICompatibleClient("http://x/v1", "qwen3:8b", transport=httpx.MockTransport(handle))
    qwen.generate("extract", "s", "hello", json_mode=True)
    assert bodies[0]["messages"][1]["content"].endswith("/no_think")


def test_a_standard_only_judges_its_own_agent() -> None:
    # "The robot respects the user" says nothing about an action of the user.
    r = _appraise(agent="user", standards=[{"standard": "robot_respects_user", "verdict": "upholds"}])
    assert r.emotions == [] and "robot's actions" in r.notes[0]
    from contextcue.agent.steps import _check_extraction

    bad = Extraction.model_validate(
        {
            **EXTRACTION,
            "appraisal": {
                "agent": "user",
                "standards": [{"standard": "robot_keeps_commitments", "verdict": "violates"}],
            },
        }
    )
    assert any("robot's actions" in p for p in _check_extraction(AgentConfig.from_seed())(bad))


def test_extraction_prompt_limits_judgements_to_concrete_actions() -> None:
    from contextcue.agent.steps import _EXTRACT_SYSTEM

    assert "Expressing a feeling" in _EXTRACT_SYSTEM and "leave standards empty" in _EXTRACT_SYSTEM


def test_declining_twice_counts_twice(engine: Engine) -> None:
    agent = Agent(engine)
    turn = agent.decide({"type": "family_visit_cancelled"}, user_emotion="sadness", text="She is not coming.")
    assert turn.strategy is not None
    first = agent.feedback(turn, "declined", "negative")
    second = agent.feedback(turn, "declined", "negative", observed_at="2027-01-01T10:00:00+00:00")
    assert first is not None and second is not None and first.id != second.id
    again = agent.decide({"type": "family_visit_cancelled"}, user_emotion="sadness")
    rank = next(r for r in again.decision.trace.ordering.ranked if r.strategy == turn.strategy.id)
    assert rank.past_declines == 2
    assert again.strategy is not None and again.strategy.id != turn.strategy.id


MISSED_PILL = {"type": "user_missed_medication", "target_activity": "medication"}


@pytest.mark.parametrize(
    ("event", "kw", "expected"),
    [
        (
            {"type": "user_missed_medication", "target_activity": "medication"},
            {"user_emotion": "apprehension"},
            "acts on",
        ),
        ({"type": "family_visit_cancelled"}, {"user_emotion": "sadness"}, "better supported"),
        ({"type": "robot_failed_commitment"}, {"user_emotion": "annoyance"}, "more directly"),
        ({"type": "family_visit_cancelled"}, {"user_emotion": "sadness"}, "declined it 2 times"),
    ],
)
def test_ranking_reason_names_the_key_that_decided(
    engine: Engine, event: dict[str, str], kw: dict[str, Any], expected: str
) -> None:
    from contextcue.agent.steps import ranking_reason

    for n in range(2 if "declined" in expected else 0):  # the video call has the most pathways; declined twice
        engine.record_experience(
            {
                "robot_id": "aria",
                "event_type": "family_visit_cancelled",
                "strategy_id": "suggest_video_call_family",
                "outcome": "declined",
                "emotional_load": "negative",
                "description": f"No call ({n}).",
            }
        )
    turn = Agent(engine).decide(event, **kw)
    assert expected in ranking_reason(turn.decision)
