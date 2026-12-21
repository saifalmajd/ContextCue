"""One agent turn: read, appraise, decide, choose, speak.

::

    user text ──► extract (LLM) ──► OCC appraisal (rules) ──► engine.decide (graph)
                                                                   │
              reply + explanation (LLM) ◄── select among the best feasible (LLM)

The engine stays the safety layer: it alone decides which strategies are
feasible, and the LLM only chooses among them. Everything a turn computed,
including each LLM exchange, is in the returned :class:`AgentTurn`.

In a conversation (:meth:`Agent.converse`), small talk such as a greeting gets a
:class:`ChatTurn` instead: a short reply that suggests nothing, with no decision.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from contextcue.agent.appraisal import AppraisalFrame, AppraisalResult, appraise
from contextcue.agent.config import AgentConfig
from contextcue.agent.llm import CallLog, LLMCall, LLMClient, LLMUnavailableError
from contextcue.agent.steps import (
    SMALL_TALK,
    Extraction,
    Narration,
    Selection,
    chat,
    choose_and_say,
    explanation_facts,
    extract,
    narrate,
    select,
)
from contextcue.engine import Engine
from contextcue.models import (
    Candidate,
    Context,
    Decision,
    EventInput,
    ExperienceInput,
    ExperienceRecorded,
    UserPreference,
)
from contextcue.vocabulary import EmotionalLoad, Outcome


class LLMExchange(BaseModel):
    model_config = ConfigDict(frozen=True)

    task: str
    attempt: int
    prompt: str
    response: str
    provider: str = ""


class AgentTurn(BaseModel):
    """Everything one turn computed, in order."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    text: str | None
    extraction: Extraction | None
    appraisal: AppraisalResult | None
    robot_emotion_source: Literal["occ_appraisal", "graph_elicits", "none"]
    context: Context
    decision: Decision
    selection: Selection | None
    strategy: Candidate | None
    reply: str
    explanation: str
    facts: list[str]
    llm: str | None
    exchanges: list[LLMExchange]


class ChatTurn(BaseModel):
    """Small talk: the robot answers, suggests nothing, and the engine is not asked."""

    model_config = ConfigDict(frozen=True)

    text: str
    reading: str
    reply: str
    llm: str | None
    exchanges: list[LLMExchange]
    strategy: None = None  # never a strategy: nothing was decided


def _exchanges(calls: list[LLMCall]) -> list[LLMExchange]:
    return [
        LLMExchange(task=c.task, attempt=c.attempt, prompt=c.prompt, response=c.response, provider=c.provider)
        for c in calls
    ]


class Agent:
    """The LLM layer on top of the engine."""

    def __init__(self, engine: Engine, llm: LLMClient | None = None, config: AgentConfig | None = None) -> None:
        self.engine = engine
        self.llm = llm
        self.config = config or AgentConfig.from_seed()

    # ------------------------------------------------------------------ turns

    def respond(
        self,
        text: str,
        *,
        observations: Sequence[str] = (),
        robot_states: list[str] | None = None,
        declined_activities: Sequence[str] = (),
        user_preferences: Sequence[UserPreference | Mapping[str, Any]] = (),
        active_interests: list[str] | None = None,
    ) -> AgentTurn:
        """A full turn from what the user said. Needs an LLM."""
        if self.llm is None:
            raise ValueError("respond() needs an LLM; use decide() with a structured event and frame instead")
        log = CallLog()
        ext = extract(self.llm, self.config, text, list(observations), log)
        return self._from_extraction(
            text,
            ext,
            log,
            robot_states=robot_states,
            declined_activities=declined_activities,
            user_preferences=user_preferences,
            active_interests=active_interests,
        )

    def converse(
        self,
        text: str,
        *,
        history: Sequence[tuple[str, str]] = (),
        observations: Sequence[str] = (),
        robot_states: list[str] | None = None,
        declined_activities: Sequence[str] = (),
        user_preferences: Sequence[UserPreference | Mapping[str, Any]] = (),
        active_interests: list[str] | None = None,
        quick: bool = False,
    ) -> AgentTurn | ChatTurn:
        """One turn of a conversation. Like :meth:`respond`, but small talk gets a :class:`ChatTurn`.

        ``history`` is the last exchanges as (user, robot) pairs, so the reply follows on
        from them. It only shapes the wording: the decision depends on ``text`` and the other arguments,
        such as ``declined_activities``.

        ``quick`` answers sooner, for a spoken conversation: the choice among the engine's shortlist and the reply
        come from one call instead of two. The choice is checked against the shortlist exactly as before; if that
        call fails, the separate steps run.
        """
        if self.llm is None:
            raise ValueError("converse() needs an LLM")
        log = CallLog()
        ext = extract(self.llm, self.config, text, list(observations), log, allow_small_talk=True)
        if ext.event_type == SMALL_TALK:
            reply = (
                ext.reply.strip()
                if ext.reply and ext.reply.strip()
                else chat(self.llm, self.config, text, log, history)
            )
            return ChatTurn(
                text=text, reading=ext.reading, reply=reply, llm=self.llm.name, exchanges=_exchanges(log.calls)
            )
        return self._from_extraction(
            text,
            ext,
            log,
            robot_states=robot_states,
            declined_activities=declined_activities,
            user_preferences=user_preferences,
            active_interests=active_interests,
            history=history,
            quick=quick,
        )

    def _from_extraction(
        self,
        text: str,
        ext: Extraction,
        log: CallLog,
        *,
        robot_states: list[str] | None,
        declined_activities: Sequence[str],
        user_preferences: Sequence[UserPreference | Mapping[str, Any]],
        active_interests: list[str] | None,
        history: Sequence[tuple[str, str]] = (),
        quick: bool = False,
    ) -> AgentTurn:
        declined = sorted({*declined_activities, *ext.declined_activities})
        return self._turn(
            text=text,
            extraction=ext,
            event=EventInput.model_validate({"type": ext.event_type, "target_activity": ext.target_activity}),
            frame=ext.appraisal,
            user_emotion=ext.user_emotion,
            robot_states=robot_states,
            declined_activities=declined,
            user_preferences=user_preferences,
            active_interests=active_interests,
            situation=ext.reading,
            log=log,
            history=history,
            quick=quick,
        )

    def decide(
        self,
        event: EventInput | Mapping[str, Any],
        frame: AppraisalFrame | Mapping[str, Any] | None = None,
        *,
        user_emotion: str | None = None,
        robot_states: list[str] | None = None,
        declined_activities: Sequence[str] = (),
        user_preferences: Sequence[UserPreference | Mapping[str, Any]] = (),
        text: str | None = None,
        active_interests: list[str] | None = None,
    ) -> AgentTurn:
        """A turn from a structured situation, e.g. set in the interface. The LLM is optional.

        Without ``frame`` the robot's emotion comes from the graph (``ELICITS``).
        """
        ev = event if isinstance(event, EventInput) else EventInput.model_validate(event)
        fr = frame if frame is None or isinstance(frame, AppraisalFrame) else AppraisalFrame.model_validate(frame)
        return self._turn(
            text=text,
            extraction=None,
            event=ev,
            frame=fr,
            user_emotion=user_emotion,
            robot_states=robot_states,
            declined_activities=list(declined_activities),
            user_preferences=user_preferences,
            active_interests=active_interests,
            situation=text or f"event {ev.type}",
            log=CallLog(),
        )

    def feedback(
        self, turn: AgentTurn, outcome: Outcome | str, emotional_load: EmotionalLoad | str
    ) -> ExperienceRecorded | None:
        """Archive the turn as an Experience once the user's reaction is known (Situation -> Experience)."""
        if turn.strategy is None:
            return None
        description = (turn.text or turn.decision.trace.resolved.event.name)[:500]
        return self.engine.record_experience(
            ExperienceInput(
                robot_id=turn.context.robot_id,
                event_type=turn.context.event.type,
                strategy_id=turn.strategy.id,
                outcome=Outcome(outcome),
                emotional_load=EmotionalLoad(emotional_load),
                description=description,
                context=turn.context.event.context,
            )
        )

    # ------------------------------------------------------------------ steps

    def _turn(
        self,
        *,
        text: str | None,
        extraction: Extraction | None,
        event: EventInput,
        frame: AppraisalFrame | None,
        user_emotion: str | None,
        robot_states: list[str] | None,
        declined_activities: Sequence[str],
        user_preferences: Sequence[UserPreference | Mapping[str, Any]],
        situation: str,
        log: CallLog,
        active_interests: list[str] | None = None,
        history: Sequence[tuple[str, str]] = (),
        quick: bool = False,
    ) -> AgentTurn:
        cfg = self.config
        appraisal = appraise(frame, cfg.goal_priorities, cfg.standards) if frame is not None else None
        robot_emotion = appraisal.robot_emotion if appraisal else None

        context = Context.model_validate(
            {
                "robot_id": cfg.robot_id,
                "event": event,
                "user_emotion": user_emotion,
                "robot_emotion": robot_emotion,
                "robot_states": robot_states,
                "active_interests": active_interests,
                "declined_activities": list(declined_activities),
                "user_preferences": list(user_preferences),
            }
        )
        decision = self.engine.decide(context)
        if robot_emotion:
            source: Literal["occ_appraisal", "graph_elicits", "none"] = "occ_appraisal"
        elif decision.robot_emotion:
            source = "graph_elicits"
        else:
            source = "none"

        llm = self.llm
        both = None
        if quick and llm is not None:
            try:
                both = choose_and_say(llm, cfg, decision, appraisal, situation, text, log, history)
            except LLMUnavailableError:  # down: the engine chooses and the template speaks, with no second wait
                llm = None
        selection = both[0] if both else select(llm, cfg, decision, appraisal, situation, log)
        strategy = None
        if selection is not None:
            pool = ([decision.chosen] if decision.chosen else []) + decision.alternatives
            strategy = next(c for c in pool if c.id == selection.strategy)
        facts = explanation_facts(decision, appraisal, selection)
        narration: Narration = both[1] if both else narrate(llm, cfg, text, facts, strategy, log, history)

        return AgentTurn(
            text=text,
            extraction=extraction,
            appraisal=appraisal,
            robot_emotion_source=source,
            context=context,
            decision=decision,
            selection=selection,
            strategy=strategy,
            reply=narration.reply,
            explanation=narration.explanation,
            facts=facts,
            llm=self.llm.name if self.llm else None,
            exchanges=_exchanges(log.calls),
        )
