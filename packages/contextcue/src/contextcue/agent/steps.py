"""The three LLM steps of a turn: read the situation, choose, and speak.

1. :func:`extract` reads what the user said (and what the robot observed) and
   returns a structured situation: the event type, the user's emotion and the
   OCC appraisal variables. Every id is checked against the catalogues.
2. :func:`select` lets the LLM choose among the engine's best *feasible*
   candidates, reasoning with the OCC appraisal. It can never pick a strategy
   the engine excluded: safety stays in the symbolic layer.
3. :func:`narrate` writes the robot's reply and an explanation of the choice,
   grounded in facts taken from the appraisal and the engine's trace.

In a conversation, :func:`extract` may also answer that the user is only making
small talk (:data:`SMALL_TALK`). Then :func:`chat` writes a short reply that
suggests nothing, and the engine is not asked: there is no strategy to choose.

Each step has a deterministic fallback, so a bad or missing LLM answer never
leaves the robot without a decision.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from contextcue.agent.appraisal import AppraisalFrame, AppraisalResult
from contextcue.agent.config import AgentConfig
from contextcue.agent.llm import CallLog, LLMClient, LLMOutputError, LLMUnavailableError, ask_json
from contextcue.models import Candidate, Decision


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- 1. extraction


class Extraction(_Model):
    """The situation, as the LLM reads it."""

    event_type: str = Field(description="Id of the event type that best describes what happened.")
    target_activity: str | None = Field(default=None, description="Activity the event is about, if any.")
    user_emotion: str | None = Field(default=None, description="The user's emotion, one of the emotion ids.")
    declined_activities: list[str] = Field(default_factory=list, description="Activities the user said no to.")
    appraisal: AppraisalFrame
    reading: str = Field(description="One sentence: how the robot understands the situation.")
    reply: str | None = Field(
        default=None,
        description="Only for small talk (event_type 'none'): what the robot says back, in the same language as the "
        "user's words (English words, English reply), which may differ from the language of 'reading'. Else leave out.",
    )


_EXTRACT_SYSTEM = """You are the perception module of {robot}, a social robot that assists an older adult at home.
Read what the user said and what the robot observed, and describe the situation in structured form.
Then appraise it from the robot's point of view, following the OCC model of emotions:
- goal_effects: how the event promotes or hinders each of the robot's goals, and how much;
- prospect: 'current' if the consequence has already happened, 'future' if it is only expected, with its likelihood;
- user_fortune: whether the event is good or bad for the user;
- agent: who caused the event (user, robot or environment);
- standards: whether the agent's action upholds or violates the robot's standards; judge only standards that are
  about the actions of that agent ('about_actions_of'). Judge only a concrete action that the text describes
  (taking or skipping a medicine, saying no, asking for help, breaking a promise). Expressing a feeling, or
  something that others did, is not an action of the user: in that case leave standards empty. Do not judge the
  user unless the text gives a clear reason; most situations need no judgement at all.
How to choose the event type: when several fit, pick the most specific one, the one that names the cause of
what the user feels (for example, missing family or friends is loneliness rather than generic sadness).
How to fill goal_effects: list every goal the event bears on, not only the most obvious one; each event type
lists the goals it usually concerns, and you may add others the text supports.
The user may write in any language; ids stay as listed. Write 'reading' in {language}.
Only use the ids listed below. Leave out what the text does not support; do not invent facts."""


def _extract_prompt(cfg: AgentConfig, text: str, observations: list[str]) -> str:
    catalogue = {
        "event_types": [{"id": e.id, "name": e.name, "actor": e.actor, "concerns": e.concerns} for e in cfg.events],
        "goals": [{"id": g.id, "priority": g.priority, "description": g.description} for g in cfg.goals],
        "standards": [
            {"id": s.id, "description": s.description, "about_actions_of": s.applies_to} for s in cfg.standards
        ],
        "activities": cfg.activities,
        "emotions": cfg.emotions,
    }
    obs = "\n".join(f"- {o}" for o in observations) or "- none"
    return (
        f"Catalogue:\n{json.dumps(catalogue, ensure_ascii=False, indent=1)}\n\n"
        f'Robot observations:\n{obs}\n\nThe user said:\n"""{text}"""'
    )


#: The event type :func:`extract` gives, in a conversation, when the user is only making small talk.
SMALL_TALK = "none"

_SMALL_TALK_RULE = f"""
If the user is only greeting, thanking, saying goodbye or making small talk, and nothing has happened that the robot
should act on, set event_type to "{SMALL_TALK}", leave the other optional fields out, set "appraisal" to an empty
object {{}}, and still write 'reading'. Anything about the user's health, feelings, plans, family or a request is
not small talk. For small talk only, also write 'reply': what the robot says back, the way a kind person would,
suggesting no activity, reminder, call or help. Write 'reply' in the language of the user's own words, whatever
language 'reading' is in: English words get an English reply, Italian words an Italian one. The reply is
spoken aloud: one or two short, warm, natural sentences; in Italian address the user formally with "Lei", warmly."""


def _check_extraction(cfg: AgentConfig, allow_small_talk: bool = False) -> Callable[[Extraction], list[str]]:
    goals, standards = set(cfg.goal_priorities), {s.id for s in cfg.standards}
    by_id = {s.id: s for s in cfg.standards}

    def check(x: Extraction) -> list[str]:
        if allow_small_talk and x.event_type == SMALL_TALK:
            return []
        problems = []
        if x.event_type not in cfg.event_ids:
            problems.append(f"event_type {x.event_type!r} is not one of {cfg.event_ids}")
        if x.user_emotion is not None and x.user_emotion not in cfg.emotions:
            problems.append(f"user_emotion {x.user_emotion!r} is not one of the emotion ids")
        for act in [x.target_activity, *x.declined_activities]:
            if act is not None and act not in cfg.activities:
                problems.append(f"activity {act!r} is not one of {cfg.activities}")
        problems += [f"unknown goal {g.goal!r}" for g in x.appraisal.goal_effects if g.goal not in goals]
        problems += [f"unknown standard {s.standard!r}" for s in x.appraisal.standards if s.standard not in standards]
        for j in x.appraisal.standards:
            target = by_id[j.standard].applies_to if j.standard in by_id else "any"
            if target not in ("any", x.appraisal.agent):
                problems.append(
                    f"standard {j.standard!r} is about the {target}'s actions, but agent is {x.appraisal.agent!r}"
                )
        return problems

    return check


def extract(
    llm: LLMClient,
    cfg: AgentConfig,
    text: str,
    observations: list[str],
    log: CallLog,
    *,
    allow_small_talk: bool = False,
) -> Extraction:
    """Read the situation from ``text``. Raises :class:`LLMOutputError` if the LLM fails twice.

    With ``allow_small_talk``, ``event_type`` may be :data:`SMALL_TALK`.
    """
    system = _EXTRACT_SYSTEM.format(robot=cfg.robot_name, language=cfg.language)
    return ask_json(
        llm,
        "extract",
        system + (_SMALL_TALK_RULE if allow_small_talk else ""),
        _extract_prompt(cfg, text, observations),
        Extraction,
        log,
        check=_check_extraction(cfg, allow_small_talk),
    )


# --------------------------------------------------------------------------- 2. selection


class LLMChoice(_Model):
    strategy: str = Field(description="Id of the chosen strategy, one of the candidates.")
    rationale: str = Field(description="Two or three sentences linking the choice to the appraisal.")


class Selection(_Model):
    """Which strategy the robot uses, and who chose it."""

    strategy: str
    chosen_by: Literal["llm", "engine"]
    rationale: str
    shortlist: list[str]
    engine_choice: str


def shortlist(decision: Decision, size: int) -> list[Candidate]:
    """The engine's best ``size`` feasible candidates, in rank order, plus any tied with the last one.

    The engine breaks ties by strategy id, which says nothing about the
    situation. Candidates with the same ranking keys as the last one kept are
    therefore all offered to the LLM: telling them apart is its job.
    """
    feasible = [c for c in ([decision.chosen] if decision.chosen else []) + decision.alternatives if c.rank]
    feasible.sort(key=lambda c: c.rank or 0)
    keys = {
        r.strategy: (r.caution_severity, r.pathway_count, r.concerned_goals_served)
        for r in decision.trace.ordering.ranked
    }
    out = feasible[:size]
    if out:
        last = keys[out[-1].id]
        out += [c for c in feasible[size:] if keys[c.id] == last]
    return out


_SELECT_SYSTEM = """You are the decision module of {robot}, a social robot that assists an older adult at home.
A symbolic engine has already filtered the robot's communication strategies: every candidate below is safe and
feasible. Choose the one that best fits the situation, using the robot's OCC appraisal (its emotion, the goals at
stake, the user's fortune and the standards involved) and the user's emotion. Respect the user's right to decline.
When the situation names a cause (a person, an activity, a need), prefer the candidate that addresses that cause
over a generic distraction. Otherwise prefer the engine's ranking unless the appraisal gives a clear reason to
choose differently. Write the rationale in {language}, in plain words: name strategies, goals and
emotions as a person would, not by their ids."""


def _candidate_view(c: Candidate) -> dict[str, object]:
    return {
        "id": c.id,
        "engine_rank": c.rank,
        "kind": c.kind,
        "focus": c.focus,
        "description": c.description,
        "proposed_by": c.pathways,
        "goals_served": c.concerned_goals_served,
        "cautions": [f.detail for f in c.cautions],
    }


def select(
    llm: LLMClient | None,
    cfg: AgentConfig,
    decision: Decision,
    appraisal: AppraisalResult | None,
    situation: str,
    log: CallLog,
) -> Selection | None:
    """Choose among the engine's shortlist; fall back to the engine's choice."""
    short = shortlist(decision, cfg.shortlist_size)
    if not short:
        return None
    ids = [c.id for c in short]
    engine_choice = ids[0]
    fallback = Selection(
        strategy=engine_choice,
        chosen_by="engine",
        rationale=decision.summary,
        shortlist=ids,
        engine_choice=engine_choice,
    )
    if llm is None or len(short) == 1:
        return fallback

    appraisal_view = (
        {
            "robot_emotion": appraisal.robot_emotion,
            "occ_emotions": [e.model_dump() for e in appraisal.emotions],
        }
        if appraisal
        else {"robot_emotion": decision.robot_emotion.id if decision.robot_emotion else None}
    )
    user_emotion = decision.trace.resolved.user_emotion
    prompt = json.dumps(
        {
            "situation": situation,
            "user_emotion": user_emotion.id if user_emotion else None,
            "appraisal": appraisal_view,
            "candidates": [_candidate_view(c) for c in short],
        },
        ensure_ascii=False,
        indent=1,
    )

    def check(x: LLMChoice) -> list[str]:
        return [] if x.strategy in ids else [f"strategy {x.strategy!r} is not one of the candidates {ids}"]

    try:
        choice = ask_json(
            llm,
            "select",
            _SELECT_SYSTEM.format(robot=cfg.robot_name, language=cfg.language),
            prompt,
            LLMChoice,
            log,
            check,
        )
    except (LLMOutputError, LLMUnavailableError):  # bad answers or every provider down: the engine decides
        return fallback
    return Selection(
        strategy=choice.strategy,
        chosen_by="llm",
        rationale=choice.rationale,
        shortlist=ids,
        engine_choice=engine_choice,
    )


# --------------------------------------------------------------------------- 3. narration


class Narration(_Model):
    reply: str = Field(description="What the robot says to the user now.")
    explanation: str = Field(description="Why the robot acted this way, in the first person, for the user.")


def explanation_facts(decision: Decision, appraisal: AppraisalResult | None, selection: Selection | None) -> list[str]:
    """The facts an explanation may use, taken from the appraisal and the trace."""
    facts: list[str] = []
    resolved = decision.trace.resolved
    facts.append(f"Event: {resolved.event.name} (context {resolved.event.context}).")
    if resolved.user_emotion:
        facts.append(f"The user's emotion: {resolved.user_emotion.id}.")
    if appraisal and appraisal.dominant:
        d = appraisal.dominant
        facts.append(f"My appraisal: {d.type.replace('_', ' ')} ({d.intensity}), because {d.because}.")
    elif decision.robot_emotion:
        facts.append(f"My emotion for this kind of event: {decision.robot_emotion.id}.")
    if selection is None:
        facts.append("No strategy was feasible, so I do not suggest anything.")
        return facts
    chosen = next(
        c for c in ([decision.chosen] if decision.chosen else []) + decision.alternatives if c.id == selection.strategy
    )
    facts.append(f"I chose: {chosen.description}")
    facts.append(f"It was proposed by the {' and '.join(chosen.pathways)} reasoning in my knowledge graph.")
    if chosen.concerned_goals_served:
        facts.append(f"It serves my goals: {', '.join(chosen.concerned_goals_served)}.")
    for f in chosen.cautions:
        facts.append(f"Caution: {f.detail}.")
    if selection.chosen_by == "llm" and selection.strategy != selection.engine_choice:
        facts.append(f"I preferred it to {selection.engine_choice} because: {selection.rationale}")
    for c in decision.alternatives:
        if c.verdict == "excluded" and c.type != "maladaptive":
            facts.append(f"I did not choose {c.id}: {'; '.join(f.detail for f in c.exclusions)}.")
    return facts


def template_explanation(facts: list[str]) -> str:
    """The explanation without an LLM: the facts, one per line."""
    return " ".join(facts)


#: How the robot talks. Replies are spoken aloud, so they are written for the ear.
SPOKEN_STYLE = """The reply is spoken aloud by a voice, so write it the way a warm native speaker talks to an older
person they care about: natural and relaxed, one or two short sentences (at most about 30 words), everyday words,
contractions in English. No lists, brackets, emoji, ids or technical words, and never mention a knowledge graph,
strategies or rules. Ask at most one question. In Italian, address the user formally with "Lei" (Le, La, Suo), but
warmly, as a native speaker would with an older person, never stiffly. Do not assume the user's gender: avoid
gendered words such as "cara" or "caro" unless the user's own words make it clear. Do not repeat a greeting or a
sentence already said in 'conversation_so_far'."""

_NARRATE_SYSTEM = (
    """You are the voice of {robot}, a warm social robot that assists an older adult at home.
Write 'reply' and 'explanation' in the language of 'user_said', so the user is answered in their own language;
if 'user_said' is empty, write in {language}.
'reply' is what you say to the user now, following the chosen strategy and never pushing an activity the user
declined. 'explanation' is shown on screen, not spoken: it tells the user, in the first person and in two or three
sentences, why you acted this way. Use only the facts given; do not add new ones.
"""
    + SPOKEN_STYLE
)

_CHAT_SYSTEM = (
    """You are {robot}, a warm social robot that keeps an older adult company at home.
The user is only making small talk: nothing needs acting on. Answer 'user_said' in its language (if it is empty, in
{language}) the way a kind person would, and do not suggest any activity, reminder, call or help.
"""
    + SPOKEN_STYLE
)


class ChatReply(_Model):
    reply: str = Field(description="What the robot says back.")


#: Said when the LLM cannot answer small talk. Neutral, and suggests nothing.
CHAT_FALLBACK = {"en": "I'm here, I'm listening.", "it": "Sono qui, La ascolto."}


def _history(history: Sequence[tuple[str, str]]) -> list[dict[str, str]]:
    return [{"user": u, "robot": r} for u, r in list(history)[-4:]]


def chat(
    llm: LLMClient,
    cfg: AgentConfig,
    text: str,
    log: CallLog,
    history: Sequence[tuple[str, str]] = (),
) -> str:
    """A short reply to small talk; suggests nothing. Falls back to a neutral sentence."""
    prompt = json.dumps({"conversation_so_far": _history(history), "user_said": text}, ensure_ascii=False, indent=1)
    try:
        return ask_json(
            llm, "chat", _CHAT_SYSTEM.format(robot=cfg.robot_name, language=cfg.language), prompt, ChatReply, log
        ).reply
    except (LLMOutputError, LLMUnavailableError):
        return CHAT_FALLBACK["it" if cfg.language.lower().startswith("ital") else "en"]


def narrate(
    llm: LLMClient | None,
    cfg: AgentConfig,
    text: str | None,
    facts: list[str],
    strategy: Candidate | None,
    log: CallLog,
    history: Sequence[tuple[str, str]] = (),
) -> Narration:
    """Write the reply and the explanation; fall back to templates."""
    fallback = Narration(
        reply=strategy.description if strategy else "",
        explanation=template_explanation(facts),
    )
    if llm is None:
        return fallback
    prompt = json.dumps(
        {
            "conversation_so_far": _history(history),
            "user_said": text,
            "strategy": strategy.model_dump(include={"id", "kind", "description", "target_activity"})
            if strategy
            else None,
            "facts": facts,
        },
        ensure_ascii=False,
        indent=1,
    )
    try:
        return ask_json(
            llm,
            "narrate",
            _NARRATE_SYSTEM.format(robot=cfg.robot_name, language=cfg.language),
            prompt,
            Narration,
            log,
        )
    except (LLMOutputError, LLMUnavailableError):  # bad answers or every provider down: the engine decides
        return fallback


# --------------------------------------------------------------------------- 2+3 in one call, for conversation


class ChoiceAndReply(_Model):
    strategy: str = Field(description="Id of the chosen strategy, one of the candidates.")
    rationale: str = Field(description="One or two sentences linking the choice to the appraisal.")
    reply: str = Field(description="What the robot says to the user now, following the chosen strategy.")
    explanation: str = Field(description="Why the robot acted this way, in the first person, for the user.")


_CHOOSE_AND_SAY_SYSTEM = (
    _SELECT_SYSTEM
    + """
Then, as the voice of {robot}, write 'reply' and 'explanation' in the language of 'user_said' (if it is empty, in
{language}). 'reply' is what you say to the user now, following the strategy you chose and never pushing an activity
the user declined. 'explanation' is shown on screen, not spoken: in the first person and in two sentences, why you
acted this way, using only the facts and the chosen candidate's details; do not add new facts.
"""
    + SPOKEN_STYLE
)


def choose_and_say(
    llm: LLMClient,
    cfg: AgentConfig,
    decision: Decision,
    appraisal: AppraisalResult | None,
    situation: str,
    text: str | None,
    log: CallLog,
    history: Sequence[tuple[str, str]] = (),
) -> tuple[Selection, Narration] | None:
    """Choose among the shortlist and write the reply in one call, to answer sooner in a conversation.

    The choice is checked exactly as in :func:`select`: it must be one of the engine's feasible shortlist. Returns
    ``None`` when there is no choice to make (fewer than two candidates) or the answer stays invalid, so the caller
    falls back to the separate steps. :class:`LLMUnavailableError` is raised, not swallowed, so that a model that did
    not answer is not asked twice more.
    """
    short = shortlist(decision, cfg.shortlist_size)
    if len(short) < 2:
        return None
    ids = [c.id for c in short]
    base = explanation_facts(decision, appraisal, None)[:-1]  # without "no strategy was feasible"
    excluded = [
        f"I did not choose {c.id}: {'; '.join(f.detail for f in c.exclusions)}."
        for c in decision.alternatives
        if c.verdict == "excluded" and c.type != "maladaptive"
    ]
    user_emotion = decision.trace.resolved.user_emotion
    prompt = json.dumps(
        {
            "conversation_so_far": _history(history),
            "user_said": text,
            "situation": situation,
            "user_emotion": user_emotion.id if user_emotion else None,
            "appraisal": {
                "robot_emotion": appraisal.robot_emotion,
                "occ_emotions": [e.model_dump() for e in appraisal.emotions],
            }
            if appraisal
            else {"robot_emotion": decision.robot_emotion.id if decision.robot_emotion else None},
            "candidates": [_candidate_view(c) for c in short],
            "facts": base + excluded,
        },
        ensure_ascii=False,
        indent=1,
    )

    def check(x: ChoiceAndReply) -> list[str]:
        return [] if x.strategy in ids else [f"strategy {x.strategy!r} is not one of the candidates {ids}"]

    try:
        out = ask_json(
            llm,
            "choose_and_say",
            _CHOOSE_AND_SAY_SYSTEM.format(robot=cfg.robot_name, language=cfg.language),
            prompt,
            ChoiceAndReply,
            log,
            check,
        )
    except LLMOutputError:  # an unavailable model is the caller's to handle: it should not be asked again
        return None
    selection = Selection(
        strategy=out.strategy, chosen_by="llm", rationale=out.rationale, shortlist=ids, engine_choice=ids[0]
    )
    return selection, Narration(reply=out.reply, explanation=out.explanation)
