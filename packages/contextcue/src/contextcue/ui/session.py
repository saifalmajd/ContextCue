"""What the interface does, without Gradio.

Every button of the page calls one function here, so the behaviour can be tested
without a browser. A :class:`Session` holds what one visitor changed (profile,
states, last turn); :class:`Services` holds what all sessions share (the engine
and the LLM).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from contextcue.agent import Agent, AgentConfig, AgentTurn, AppraisalFrame, LLMClient, Standard
from contextcue.engine import Engine
from contextcue.models import Decision, ExperienceRecorded
from contextcue.ui.i18n import t
from contextcue.ui.names import because, name, reason

#: Values of the effect selector for each goal in the manual tab.
NO_EFFECT = "none"
EFFECTS = [NO_EFFECT, "promotes", "hinders"]
DEGREES = ["slight", "moderate", "strong"]
PRIORITIES = ["low", "medium", "high"]


@dataclass
class Services:
    """Shared by every session: the engine and a way to get an LLM."""

    engine: Engine
    llm_factory: Callable[[str | None], LLMClient] | None = None
    default_model: str | None = None
    _llms: dict[str | None, LLMClient] = field(default_factory=dict)

    @property
    def llm_available(self) -> bool:
        return self.llm_factory is not None

    def llm(self, model: str | None) -> LLMClient | None:
        if self.llm_factory is None:
            return None
        if model not in self._llms:
            self._llms[model] = self.llm_factory(model)
        return self._llms[model]


@dataclass
class Session:
    """What one visitor changed. Kept in a ``gr.State``."""

    config: AgentConfig
    use_llm: bool = True
    model: str | None = None
    states: list[str] | None = None  # None: the states in the graph
    last_turn: AgentTurn | None = None  # the one feedback applies to
    last_chat: AgentTurn | None = None  # shown in the conversation tab
    last_manual: tuple[AgentTurn, AgentTurn] | None = None  # shown in the manual tab (turn, baseline)
    experiences: list[ExperienceRecorded] = field(default_factory=list)


def new_session(services: Services) -> Session:
    return Session(config=AgentConfig.from_seed(), use_llm=services.llm_available, model=services.default_model)


def agent_for(services: Services, session: Session, *, with_llm: bool = True) -> Agent:
    llm = services.llm(session.model) if (with_llm and session.use_llm) else None
    return Agent(services.engine, llm, session.config)


# --------------------------------------------------------------------------- turns


def chat_turn(
    services: Services,
    session: Session,
    text: str,
    observations: str = "",
    declined: Sequence[str] = (),
) -> AgentTurn:
    """One turn from what the user said. Needs an LLM."""
    obs = [line.strip() for line in observations.splitlines() if line.strip()]
    turn = agent_for(services, session).respond(
        text, observations=obs, robot_states=session.states, declined_activities=list(declined)
    )
    session.last_turn = turn
    return turn


def build_frame(
    config: AgentConfig,
    goal_effects: Sequence[tuple[str, str]],
    prospect: str,
    likelihood: str,
    user_fortune: str,
    user_fortune_degree: str,
    agent: str,
    upheld: Sequence[str],
    violated: Sequence[str],
    judgement_degree: str,
) -> AppraisalFrame:
    """The appraisal frame from the manual tab. ``goal_effects`` has one (effect, degree) per goal, in order."""
    effects = [
        {"goal": g.id, "effect": eff, "degree": deg}
        for g, (eff, deg) in zip(config.goals, goal_effects, strict=True)
        if eff != NO_EFFECT
    ]
    judgements = [{"standard": s, "verdict": "upholds", "degree": judgement_degree} for s in upheld]
    judgements += [{"standard": s, "verdict": "violates", "degree": judgement_degree} for s in violated]
    return AppraisalFrame.model_validate(
        {
            "goal_effects": effects,
            "prospect": prospect,
            "likelihood": likelihood,
            "user_fortune": user_fortune,
            "user_fortune_degree": user_fortune_degree,
            "agent": agent,
            "standards": judgements,
        }
    )


def manual_turn(
    services: Services,
    session: Session,
    event: str,
    target_activity: str | None,
    user_emotion: str | None,
    frame: AppraisalFrame,
    declined: Sequence[str] = (),
    use_llm: bool = False,
) -> tuple[AgentTurn, AgentTurn]:
    """A turn from a structured situation, and the same situation with the graph emotion only."""
    ev: dict[str, Any] = {"type": event}
    if target_activity:
        ev["target_activity"] = target_activity
    kwargs: dict[str, Any] = {
        "user_emotion": user_emotion or None,
        "robot_states": session.states,
        "declined_activities": list(declined),
    }
    agent = agent_for(services, session, with_llm=use_llm)
    turn = agent.decide(ev, frame, **kwargs)
    baseline = agent_for(services, session, with_llm=False).decide(ev, None, **kwargs)
    session.last_turn = turn
    return turn, baseline


def record_feedback(services: Services, session: Session, outcome: str, load: str, lang: str) -> str:
    """Save the last turn as an Experience."""
    if session.last_turn is None:
        return t(lang, "msg_no_turn")
    if session.last_turn.strategy is None:
        return t(lang, "msg_no_strategy")
    rec = agent_for(services, session, with_llm=False).feedback(session.last_turn, outcome, load)
    assert rec is not None
    if not rec.created:
        return t(lang, "msg_already", id=rec.id)
    session.experiences.append(rec)
    return t(lang, "msg_recorded", id=rec.id, outcome=outcome, load=load)


def experiences_rows(session: Session, lang: str) -> list[list[str]]:
    return [
        [name("event", e.event_type, lang), name("strategy", e.strategy_id, lang), name("value", e.outcome, lang), e.id]
        for e in session.experiences
    ]


# --------------------------------------------------------------------------- profile


def graph_states(services: Services, session: Session) -> list[str]:
    robot = services.engine.store.get_robot(session.config.robot_id)
    return list(robot.states) if robot else []


def apply_profile(
    services: Services,
    session: Session,
    priorities: Sequence[str],
    standards_rows: Sequence[Sequence[Any]],
    reply_language: str,
    shortlist_size: int,
    use_llm: bool,
    model: str | None,
    states: Sequence[str],
) -> None:
    """Replace the session's profile. Raises ``ValueError`` with a readable message on bad input."""
    goals = [g.model_copy(update={"priority": p}) for g, p in zip(session.config.goals, priorities, strict=True)]
    standards: list[Standard] = []
    for row in standards_rows:
        sid = str(row[0] or "").strip()
        desc = str(row[1] or "").strip() if len(row) > 1 else ""
        if not sid:
            continue
        try:
            known = {x.id: x.applies_to for x in session.config.standards}
            standards.append(Standard(id=sid, description=desc or sid, applies_to=known.get(sid, "any")))
        except Exception as err:  # pydantic gives a long message; keep it short
            raise ValueError(f"standard id {sid!r} must be lower_snake_case") from err
    session.config = session.config.model_copy(
        update={
            "goals": goals,
            "standards": standards,
            "language": reply_language,
            "shortlist_size": int(shortlist_size),
        }
    )
    session.use_llm = bool(use_llm) and services.llm_available
    session.model = (model or "").strip() or None
    session.states = list(states)


def localize_standards(session: Session, lang: str) -> list[list[str]]:
    """Rows for the standards table in ``lang``.

    The default standards get their description in ``lang``; standards the user
    added or edited are left as they are.
    """
    from contextcue.agent.appraisal import DEFAULT_STANDARDS

    defaults = {d.id: d.description for d in DEFAULT_STANDARDS}
    out: list[Standard] = []
    for std in session.config.standards:
        known = {defaults.get(std.id), name("standard_desc", std.id, "it", "")}
        if std.id in defaults and std.description in known:
            desc = defaults[std.id] if lang == "en" else name("standard_desc", std.id, "it", defaults[std.id])
            std = std.model_copy(update={"description": desc})
        out.append(std)
    session.config = session.config.model_copy(update={"standards": out})
    return [[x.id, x.description] for x in out]


def save_states(services: Services, session: Session, states: Sequence[str], lang: str) -> str:
    res = services.engine.set_robot_state({"robot_id": session.config.robot_id, "states": list(states)})
    session.states = None  # follow the graph again
    return t(lang, "msg_states_saved", states=", ".join(res.states) or "-")


def robot_card(services: Services, session: Session, lang: str) -> str:
    robot = services.engine.store.get_robot(session.config.robot_id)
    if robot is None:
        return ""
    caps = ", ".join(c.replace("_", " ") for c in robot.capabilities)
    states = ", ".join(name("state", x, lang) for x in robot.states) or "-"
    return (
        f"**{robot.name}** · {name('role', robot.role, lang)} · {name('personality', robot.personality, lang)}  \n"
        f"{t(lang, 'capabilities')}: {caps}  \n"
        f"{t(lang, 'graph_states')}: **{states}**"
    )


def interests_rows(services: Services, session: Session, lang: str) -> list[list[str]]:
    hits = services.engine.store.query_interest_pathway(session.config.robot_id)
    return [[name("interest", h.interest, lang), name("strategy", h.strategy, lang)] for h in hits]


# --------------------------------------------------------------------------- formatting


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return ""
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _strategy(c: Any, lang: str) -> str:
    return name("strategy", c.id, lang, c.name)


def _excluded(turn: AgentTurn) -> list[Any]:
    return [c for c in turn.decision.alternatives if c.verdict == "excluded"]


def _emotion_line(turn: AgentTurn, lang: str) -> str:
    d = turn.decision
    if turn.appraisal and turn.appraisal.dominant:
        dom = turn.appraisal.dominant
        return (
            f"**{name('emotion', dom.plutchik, lang)}** ({name('value', dom.intensity, lang)}) · "
            f"{t(lang, 'occ_label')}: {name('occ', dom.type, lang)}"
        )
    if d.robot_emotion:
        return f"**{name('emotion', d.robot_emotion.id, lang)}** · {t(lang, 'source_graph')}"
    return t(lang, "no_emotion")


def summary_markdown(turn: AgentTurn, lang: str) -> str:
    """The result in a few lines: robot emotion, strategy, who chose it, what was excluded."""
    lines = [f"{t(lang, 'summary_emotion')}: {_emotion_line(turn, lang)}"]
    if turn.strategy:
        by = (
            t(lang, "chosen_by_llm")
            if turn.selection and turn.selection.chosen_by == "llm"
            else t(lang, "chosen_by_engine")
        )
        lines.append(f"{t(lang, 'summary_strategy')}: **{_strategy(turn.strategy, lang)}** · {by}")
        if lang == "en":
            lines.append(f"*{turn.strategy.description}*")
    else:
        lines.append(f"{t(lang, 'summary_strategy')}: {t(lang, 'nothing_feasible')}")
    if turn.llm and turn.reply:
        lines.append(f"{t(lang, 'summary_says')}: «{turn.reply}»")
    excl = [f"{_strategy(c, lang)} ({'; '.join(reason(f, lang) for f in c.exclusions)})" for c in _excluded(turn)]
    if excl:
        lines.append(f"{t(lang, 'summary_excluded')}: " + " · ".join(excl))
    return "  \n".join(lines)


def explanation_text(turn: AgentTurn, lang: str) -> str:
    """The LLM's explanation, or one built from the trace in ``lang`` when there was no LLM."""
    if turn.llm:
        return turn.explanation
    it = lang == "it"
    parts: list[str] = []
    if turn.appraisal and turn.appraisal.dominant:
        dom = turn.appraisal.dominant
        occ, emo = name("occ", dom.type, lang), name("emotion", dom.plutchik, lang)
        why = because(dom.because, lang)
        if it:
            parts.append(
                f"Ho valutato la situazione come {occ} ({name('value', dom.intensity, lang)}), "
                f"perché {why}. Per questo provo {emo}."
            )
        else:
            parts.append(f"I appraised the situation as {occ} ({dom.intensity}), because {why}. So I feel {emo}.")
    elif turn.decision.robot_emotion:
        emo = name("emotion", turn.decision.robot_emotion.id, lang)
        parts.append(f"Per questo tipo di evento provo {emo}." if it else f"For this kind of event I feel {emo}.")
    if turn.strategy:
        s = _strategy(turn.strategy, lang)
        via = {"emotion": "alle emozioni", "interest": "ai miei interessi", "experience": "alle esperienze passate"}
        via_en = {"emotion": "emotions", "interest": "my interests", "experience": "past experiences"}
        paths = (" e " if it else " and ").join((via if it else via_en)[p] for p in turn.strategy.pathways)
        goals = ", ".join(name("goal", g, lang) for g in turn.strategy.concerned_goals_served)
        if it:
            parts.append(
                f"Ho scelto «{s}», che il mio grafo propone grazie {paths}"
                + (f" e che aiuta i miei obiettivi ({goals})." if goals else ".")
            )
        else:
            parts.append(
                f"I chose “{s}”, which my graph proposes based on {paths}"
                + (f" and which serves my goals ({goals})." if goals else ".")
            )
    excl = [c for c in _excluded(turn) if c.type != "maladaptive"]
    if excl:
        items = "; ".join(f"{_strategy(c, lang)} ({', '.join(reason(f, lang) for f in c.exclusions)})" for c in excl)
        parts.append(f"Ho escluso: {items}." if it else f"I left out: {items}.")
    return " ".join(parts)


def trace_markdown(turn: AgentTurn, lang: str) -> str:
    """The full trace: reading, appraisal, pathways, candidates, choice."""
    parts: list[str] = []
    d: Decision = turn.decision
    if turn.extraction:
        ex = turn.extraction
        parts.append(
            f"#### {t(lang, 'h_reading')}\n{ex.reading}  \n"
            f"{t(lang, 'event_label')}: {name('event', ex.event_type, lang)} · "
            f"{t(lang, 'user_emotion_label')}: {name('emotion', ex.user_emotion, lang)}"
        )
    if turn.appraisal:
        a = turn.appraisal
        rows: list[list[object]] = [
            [
                name("occ", e.type, lang),
                name("value", e.intensity, lang),
                e.score,
                name("emotion", e.plutchik, lang),
                because(e.because, lang),
            ]
            for e in a.emotions
        ]
        body = _table(
            [t(lang, k) for k in ("col_occ", "col_intensity", "col_score", "col_plutchik", "col_because")], rows
        )
        parts.append(f"#### {t(lang, 'h_appraisal')}\n{body or t(lang, 'no_emotion')}")
        if a.notes:
            parts.append(f"*{t(lang, 'h_notes')}:* " + "; ".join(a.notes))

    hit_rows: list[list[object]] = []
    for pathway, hits in d.trace.pathways.items():
        for h in hits:
            path = " → ".join([h.path[0].start.id, *(f"{e.type} → {e.end.id}" for e in h.path)]) if h.path else ""
            hit_rows.append([name("value", pathway, lang), name("strategy", h.strategy, lang), f"`{path}`"])
    parts.append(
        f"#### {t(lang, 'h_pathways')}\n"
        + _table([t(lang, k) for k in ("col_pathway", "col_strategy", "col_evidence")], hit_rows)
    )

    cands = ([d.chosen] if d.chosen else []) + d.alternatives
    cands.sort(key=lambda c: (c.rank is None, c.rank or 0, c.id))
    cand_rows: list[list[object]] = [
        [
            c.rank or "-",
            _strategy(c, lang),
            name("value", c.verdict, lang),
            "; ".join(reason(f, lang) for f in [*c.exclusions, *c.cautions]),
        ]
        for c in cands
    ]
    parts.append(
        f"#### {t(lang, 'h_candidates')}\n"
        + _table([t(lang, k) for k in ("col_rank", "col_strategy", "col_verdict", "col_reasons")], cand_rows)
    )

    if turn.selection:
        s = turn.selection
        by = t(lang, "chosen_by_llm") if s.chosen_by == "llm" else t(lang, "chosen_by_engine")
        short = ", ".join(name("strategy", x, lang) for x in s.shortlist)
        parts.append(
            f"#### {t(lang, 'h_choice')}\n**{name('strategy', s.strategy, lang)}** ({by})  \n"
            f"{t(lang, 'shortlist_label')}: {short}  \n"
            f"{t(lang, 'engine_choice')}: {name('strategy', s.engine_choice, lang)}"
            + (f"  \n{t(lang, 'rationale')}: {s.rationale}" if s.chosen_by == "llm" else "")
        )
    return "\n\n".join(parts)


def exchanges_json(turn: AgentTurn) -> list[dict[str, Any]]:
    return [json.loads(e.model_dump_json()) for e in turn.exchanges]


def comparison_markdown(turn: AgentTurn, baseline: AgentTurn, lang: str) -> str:
    def row(label: str, x: AgentTurn) -> list[object]:
        emo = name("emotion", x.decision.robot_emotion.id, lang) if x.decision.robot_emotion else "-"
        return [label, emo, _strategy(x.strategy, lang) if x.strategy else "-"]

    same = (turn.strategy.id if turn.strategy else None) == (baseline.strategy.id if baseline.strategy else None)
    table = _table(
        ["", t(lang, "h_robot_emotion"), t(lang, "col_strategy")],
        [row(t(lang, "cmp_with"), turn), row(t(lang, "cmp_without"), baseline)],
    )
    return table + "\n\n" + (t(lang, "cmp_same") if same else f"**{t(lang, 'cmp_diff')}**")
