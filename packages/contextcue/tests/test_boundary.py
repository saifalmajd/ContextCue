"""The decision boundary: the engine decides, the LLM only reads the user and phrases the decision.

Whatever the model answers (malformed JSON, a refusal, nothing at all because every
provider is down), the strategy the robot uses is the engine's first feasible one, and a
failure never invents a decision. The model is never asked to choose.
"""

from __future__ import annotations

from typing import Any

import pytest

from contextcue import Engine, MemoryStore
from contextcue.agent import (
    Agent,
    FallbackLLM,
    LLMOutputError,
    LLMUnavailableError,
    ScriptedLLM,
    llm_from_env,
)

PILL = {
    "event_type": "user_missed_medication",
    "target_activity": "medication",
    "user_emotion": "apprehension",
    "appraisal": {
        "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
        "prospect": "future",
        "likelihood": "medium",
    },
    "reading": "The user forgot a pill.",
}
BORED = {
    "event_type": "user_expresses_boredom",
    "user_emotion": "boredom",
    "appraisal": {"goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "moderate"}]},
    "reading": "The user is bored.",
}
REFUSAL = "I'm sorry, but I can't help with that request."


@pytest.fixture
def engine() -> Engine:
    return Engine(MemoryStore.from_seed())


def _llm(extract: Any = PILL, narrate: Any = None, name: str = "scripted") -> ScriptedLLM:
    answers = {"extract": extract, "narrate": narrate}

    def handler(task: str, system: str, prompt: str) -> Any:
        assert task in answers, f"the LLM was asked to {task}: it should only read and speak"
        a = answers[task]
        if isinstance(a, Exception):
            raise a
        if a is None:
            return {"reply": "Ok.", "explanation": "Because."}
        return a.pop(0) if isinstance(a, list) else a

    return ScriptedLLM(handler, name=name)


def _allowed(turn: Any) -> set[str]:
    d = turn.decision
    pool = ([d.chosen] if d.chosen else []) + d.alternatives
    return {c.id for c in pool if c.verdict != "excluded"}


# --------------------------------------------------------------------------- malformed output and refusal


def test_a_malformed_reply_falls_back_to_the_template(engine: Engine) -> None:
    llm = _llm(narrate=["```json\n{oops}```", "null"])
    turn = Agent(engine, llm).respond("I forgot my pill")
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.strategy is not None and turn.strategy.id == turn.decision.chosen.id  # type: ignore[union-attr]
    assert turn.reply == turn.strategy.description  # template, not the broken answer


def test_a_refusal_to_read_the_situation_makes_no_decision(engine: Engine) -> None:
    with pytest.raises(LLMOutputError):
        Agent(engine, _llm(extract=REFUSAL)).respond("I forgot my pill")


def test_a_refusal_to_speak_keeps_the_engine_decision(engine: Engine) -> None:
    turn = Agent(engine, _llm(narrate=REFUSAL)).respond("I forgot my pill")
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.strategy is not None and turn.strategy.id in _allowed(turn)
    assert REFUSAL not in turn.reply


def test_the_robot_always_uses_the_engines_first_feasible_strategy(engine: Engine) -> None:
    for extraction, states in ((PILL, None), (BORED, ["low_battery"])):
        turn = Agent(engine, _llm(extract=extraction)).respond("text", robot_states=states)
        assert turn.strategy is not None and turn.strategy.id in _allowed(turn)
        assert turn.strategy.id == turn.decision.trace.ordering.ranked[0].strategy
        assert [e.task for e in turn.exchanges] == ["extract", "narrate"]


def test_low_battery_never_lets_the_robot_suggest_a_walk(engine: Engine) -> None:
    llm = _llm(extract=BORED)
    turn = Agent(engine, llm).respond("I'm bored", robot_states=["low_battery"])
    walk = next(c for c in turn.decision.alternatives if c.id == "suggest_walk")
    assert walk.verdict == "excluded" and any(f.rule == "state_limit" for f in walk.exclusions)
    assert turn.strategy is not None and turn.strategy.id != "suggest_walk"


def test_declining_is_respected_whatever_the_model_says(engine: Engine) -> None:
    declined = {
        "event_type": "user_declines_activity",
        "target_activity": "gardening",
        "user_emotion": "annoyance",
        "declined_activities": ["gardening"],
        "appraisal": {"agent": "user"},
        "reading": "The user does not want to garden.",
    }
    llm = _llm(extract=declined)
    turn = Agent(engine, llm).respond("No gardening today")
    garden = next(c for c in turn.decision.alternatives if c.id == "suggest_gardening")
    assert garden.verdict == "excluded" and any(f.rule == "right_to_decline" for f in garden.exclusions)
    assert turn.strategy is not None and turn.strategy.id != "suggest_gardening"


def test_a_robot_mistake_ends_in_an_apology_chosen_by_the_engine(engine: Engine) -> None:
    mistake = {
        "event_type": "robot_failed_commitment",
        "user_emotion": "anger",
        "appraisal": {
            "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
            "agent": "robot",
            "standards": [{"standard": "robot_keeps_commitments", "verdict": "violates", "degree": "strong"}],
        },
        "reading": "I forgot to remind the user, and they are angry with me.",
    }
    turn = Agent(engine, _llm(extract=mistake)).respond("You forgot to remind me!")
    assert turn.context.robot_emotion == "remorse"
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.strategy is not None and turn.strategy.id == "apologize_and_repair"


# --------------------------------------------------------------------------- providers


class _Down:
    def __init__(self, name: str, kind: str = "busy") -> None:
        self.name = name
        self.kind = kind
        self.calls = 0

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        self.calls += 1
        raise LLMUnavailableError(self.kind, f"{self.name} is down")


def _local_model(name: str = "ollama:qwen3:4b") -> ScriptedLLM:
    return _llm(name=name)


def test_gemini_out_of_quota_hands_over_to_local_ollama(engine: Engine) -> None:
    gemini = _Down("gemini:gemini-3.5-flash-lite", kind="quota")
    chain = FallbackLLM([gemini, _local_model()])
    turn = Agent(engine, chain).respond("I forgot my pill")
    assert gemini.calls == 2  # both LLM steps (read, speak) tried Gemini first
    assert {e.provider for e in turn.exchanges} == {"ollama:qwen3:4b"}
    assert turn.strategy is not None and turn.strategy.id == "remind_medication"


def test_the_configured_chain_is_gemini_then_ollama() -> None:
    pytest.importorskip("google.genai")
    env = {
        "GEMINI_API_KEY": "test-key-not-used",
        "CONTEXTCUE_LLM": "gemini,ollama",
        "CONTEXTCUE_OLLAMA_MODEL": "qwen3:4b",
    }
    chain = llm_from_env(env=env)
    assert isinstance(chain, FallbackLLM)
    assert [c.name for c in chain.clients] == ["gemini:gemini-3.5-flash-lite", "ollama:qwen3:4b"]


def test_both_providers_down_before_reading_makes_no_decision(engine: Engine) -> None:
    chain = FallbackLLM([_Down("gemini"), _Down("ollama")])
    with pytest.raises(LLMUnavailableError):
        Agent(engine, chain).respond("I forgot my pill")


def test_both_providers_down_after_reading_keeps_the_engine_decision(engine: Engine) -> None:
    class DiesAfterReading:
        name = "flaky"

        def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
            if task == "extract":
                import json

                return json.dumps(PILL)
            raise LLMUnavailableError("busy", "gone")

    turn = Agent(engine, DiesAfterReading()).respond("I forgot my pill")
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.strategy is not None and turn.reply == turn.strategy.description
    assert turn.explanation.startswith("Event:")
