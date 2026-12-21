"""Conversation: small talk decides nothing, the reply is written for speech, and history only shapes wording."""

from __future__ import annotations

import json
from typing import Any

import pytest

from contextcue import Engine, MemoryStore
from contextcue.agent import SMALL_TALK, Agent, AgentTurn, ChatTurn, LLMOutputError, LLMUnavailableError, ScriptedLLM
from contextcue.agent.demo import SCENARIOS, scripted_llm, small_talk_reply
from contextcue.agent.steps import CHAT_FALLBACK, SPOKEN_STYLE


@pytest.fixture()
def engine() -> Engine:
    return Engine(MemoryStore.from_seed())


class SpyEngine(Engine):
    def __init__(self) -> None:
        super().__init__(MemoryStore.from_seed())
        self.decisions = 0

    def decide(self, context: Any) -> Any:
        self.decisions += 1
        return super().decide(context)


@pytest.mark.parametrize(
    ("text", "start"),
    [
        ("Hello there!", "Hello!"),
        ("Buongiorno, come sta?", "Sto bene"),
        ("Grazie mille", "Si figuri"),
        ("thanks a lot", "You're welcome"),
        ("Arrivederci", "A più tardi"),
        ("The weather is nice", "I'm listening"),
    ],
)
def test_scripted_small_talk_answers_in_the_users_language(text: str, start: str) -> None:
    assert small_talk_reply(text).startswith(start)


def test_small_talk_never_reaches_the_engine() -> None:
    spy = SpyEngine()
    turn = Agent(spy, scripted_llm()).converse("Hello there!")
    assert isinstance(turn, ChatTurn)
    assert turn.strategy is None
    assert spy.decisions == 0
    assert [e.task for e in turn.exchanges] == ["extract", "chat"]


def test_a_real_situation_still_goes_through_the_engine() -> None:
    spy = SpyEngine()
    turn = Agent(spy, scripted_llm()).converse(SCENARIOS[0].text_it, history=[("Buongiorno", "Buongiorno!")])
    assert isinstance(turn, AgentTurn)
    assert turn.strategy is not None and turn.strategy.id == "remind_medication"
    assert spy.decisions == 1
    assert turn.reply == SCENARIOS[0].reply_it


def test_history_shapes_the_wording_not_the_decision(engine: Engine) -> None:
    agent = Agent(engine, scripted_llm())
    alone = agent.converse(SCENARIOS[1].text)
    after = agent.converse(SCENARIOS[1].text, history=[(SCENARIOS[0].text, SCENARIOS[0].reply)])
    assert isinstance(alone, AgentTurn) and isinstance(after, AgentTurn)
    assert alone.decision.to_json() == after.decision.to_json()
    narrate = json.loads(next(e.prompt for e in after.exchanges if e.task == "narrate"))
    assert narrate["conversation_so_far"] == [{"user": SCENARIOS[0].text, "robot": SCENARIOS[0].reply}]
    # the earlier demo sentence in the history does not make the scripted LLM answer the wrong scenario
    assert after.reply == SCENARIOS[1].reply


def test_respond_still_never_returns_small_talk(engine: Engine) -> None:
    """respond() keeps its contract: an AgentTurn, and 'none' is not an event type."""
    llm = ScriptedLLM(lambda task, system, prompt: {"event_type": SMALL_TALK, "appraisal": {}, "reading": "chat"})
    with pytest.raises(LLMOutputError):
        Agent(engine, llm).respond("Hello")
    assert "set event_type to" not in llm.calls[0][1]  # the small-talk rule is only offered in a conversation


def _chat_llm(reply: Any) -> ScriptedLLM:
    def handler(task: str, system: str, prompt: str) -> Any:
        if task == "extract":
            return {"event_type": SMALL_TALK, "appraisal": {}, "reading": "small talk"}
        if isinstance(reply, Exception):
            raise reply
        return reply

    return ScriptedLLM(handler)


@pytest.mark.parametrize("failure", [LLMUnavailableError("busy", "503"), "not json at all"])
def test_small_talk_falls_back_to_a_neutral_sentence(engine: Engine, failure: Any) -> None:
    turn = Agent(engine, _chat_llm(failure)).converse("Hi")
    assert isinstance(turn, ChatTurn)
    assert turn.reply == CHAT_FALLBACK["en"]


def test_the_chat_prompt_forbids_suggestions_and_asks_for_spoken_style(engine: Engine) -> None:
    seen: dict[str, str] = {}

    def handler(task: str, system: str, prompt: str) -> Any:
        seen[task] = system
        if task == "extract":
            return {"event_type": SMALL_TALK, "appraisal": {}, "reading": "small talk"}
        return {"reply": "Ciao!"}

    Agent(engine, ScriptedLLM(handler)).converse("Ciao")
    assert "do not suggest any activity" in seen["chat"]
    assert SPOKEN_STYLE in seen["chat"]
    assert '"Lei"' in SPOKEN_STYLE and "contractions" in SPOKEN_STYLE


def test_narration_is_written_for_speech(engine: Engine) -> None:
    systems: list[str] = []
    base = scripted_llm()

    def handler(task: str, system: str, prompt: str) -> Any:
        systems.append(system)
        return json.loads(base.generate(task, system, prompt, json_mode=True))

    Agent(engine, ScriptedLLM(handler)).respond(SCENARIOS[0].text)
    assert SPOKEN_STYLE in systems[-1]
    assert "shown on screen, not spoken" in systems[-1]


def test_converse_needs_an_llm(engine: Engine) -> None:
    with pytest.raises(ValueError):
        Agent(engine).converse("Hello")


def test_small_talk_cannot_bring_back_an_excluded_strategy(engine: Engine) -> None:
    """A conversation turn that is a real situation keeps every exclusion of the engine."""
    turn = Agent(engine, scripted_llm()).converse(SCENARIOS[2].text, history=[("Hi", "Hello!")])
    assert isinstance(turn, AgentTurn)
    excluded = {c.id for c in turn.decision.alternatives if c.verdict == "excluded"}
    assert "suggest_gardening" in excluded
    assert turn.strategy is not None and turn.strategy.id not in excluded


# --------------------------------------------------------------------------- answering sooner in a call


def _with(task: str, answer: Any) -> ScriptedLLM:
    """The demo script, except that ``task`` answers ``answer`` (a value, or an exception to raise)."""
    base = scripted_llm()

    def handler(t: str, system: str, prompt: str) -> Any:
        if t == task:
            if isinstance(answer, BaseException):
                raise answer
            return answer
        return base.handler(t, system, prompt)

    return ScriptedLLM(handler)


def test_quick_turns_choose_and_reply_in_one_call(engine: Engine) -> None:
    text = SCENARIOS[0].text_it
    slow = Agent(engine, scripted_llm()).converse(text)
    quick = Agent(engine, scripted_llm()).converse(text, quick=True)
    assert isinstance(slow, AgentTurn) and isinstance(quick, AgentTurn)
    assert [e.task for e in slow.exchanges] == ["extract", "select", "narrate"]
    assert [e.task for e in quick.exchanges] == ["extract", "choose_and_say"]
    assert quick.strategy is not None and slow.strategy is not None
    assert quick.strategy.id == slow.strategy.id
    assert quick.selection is not None and quick.selection.chosen_by == "llm"
    assert quick.reply and quick.explanation


def test_a_quick_choice_outside_the_shortlist_is_refused(engine: Engine) -> None:
    bad = {"strategy": "do_anything", "rationale": "r", "reply": "Let's go!", "explanation": "e"}
    turn = Agent(engine, _with("choose_and_say", bad)).converse(SCENARIOS[0].text_it, quick=True)
    assert isinstance(turn, AgentTurn)
    tasks = [e.task for e in turn.exchanges]
    assert tasks == ["extract", "choose_and_say", "choose_and_say", "select", "narrate"]  # retry, then the steps
    assert turn.selection is not None and turn.strategy is not None
    assert turn.strategy.id in turn.selection.shortlist and turn.strategy.id != "do_anything"
    assert turn.reply != "Let's go!"


def test_a_model_that_is_down_is_not_asked_again_in_the_same_turn(engine: Engine) -> None:
    llm = _with("choose_and_say", LLMUnavailableError("busy", "timed out"))
    turn = Agent(engine, llm).converse(SCENARIOS[0].text_it, quick=True)
    assert isinstance(turn, AgentTurn)
    assert [t for t, _ in llm.calls] == ["extract", "choose_and_say"]  # no select, no narrate after the failure
    assert turn.selection is not None and turn.selection.chosen_by == "engine"
    assert turn.reply  # the template still answers


def test_small_talk_can_come_back_with_its_reply_in_one_call() -> None:
    spy = SpyEngine()
    said = {"event_type": SMALL_TALK, "appraisal": {}, "reading": "A greeting.", "reply": "Hello! Lovely to hear you."}
    turn = Agent(spy, _with("extract", said)).converse("Hello there!", quick=True)
    assert isinstance(turn, ChatTurn)
    assert turn.reply == "Hello! Lovely to hear you."
    assert [e.task for e in turn.exchanges] == ["extract"]
    assert spy.decisions == 0
