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
    last_turn: AgentTurn | None = None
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


def experiences_rows(session: Session) -> list[list[str]]:
    return [[e.id, e.event_type, e.strategy_id, e.context, e.outcome] for e in session.experiences]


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
            standards.append(Standard(id=sid, description=desc or sid))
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


def save_states(services: Services, session: Session, states: Sequence[str], lang: str) -> str:
    res = services.engine.set_robot_state({"robot_id": session.config.robot_id, "states": list(states)})
    session.states = None  # follow the graph again
    return t(lang, "msg_states_saved", states=", ".join(res.states) or "-")


def robot_card(services: Services, session: Session, lang: str) -> str:
    robot = services.engine.store.get_robot(session.config.robot_id)
    if robot is None:
        return ""
    return (
        f"**{robot.name}** · {robot.role}  \n{robot.personality}  \n"
        f"{t(lang, 'capabilities')}: `{', '.join(robot.capabilities)}`  \n"
        f"{t(lang, 'graph_states')}: `{', '.join(robot.states) or '-'}`"
    )


def interests_rows(services: Services, session: Session) -> list[list[str]]:
    hits = services.engine.store.query_interest_pathway(session.config.robot_id)
    return [[h.interest, h.strategy] for h in hits]


# --------------------------------------------------------------------------- formatting


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return ""
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _reasons(c: Any) -> str:
    firings = list(c.exclusions) + list(c.cautions)
    return "; ".join(f.detail for f in firings)


def trace_markdown(turn: AgentTurn, lang: str) -> str:
    """The turn's trace as Markdown: reading, appraisal, robot emotion, pathways, candidates, choice."""
    parts: list[str] = []
    d: Decision = turn.decision
    if turn.extraction:
        ex = turn.extraction
        parts.append(
            f"#### {t(lang, 'h_reading')}\n{ex.reading}  \n"
            f"{t(lang, 'event_label')}: `{ex.event_type}` · {t(lang, 'user_emotion_label')}: `{ex.user_emotion}`"
        )
    if turn.appraisal:
        a = turn.appraisal
        rows: list[list[object]] = [[e.type, e.intensity, e.score, e.plutchik, e.because] for e in a.emotions]
        body = _table(
            [t(lang, k) for k in ("col_occ", "col_intensity", "col_score", "col_plutchik", "col_because")], rows
        )
        parts.append(f"#### {t(lang, 'h_appraisal')}\n{body or t(lang, 'no_emotion')}")
        if a.notes:
            parts.append(f"*{t(lang, 'h_notes')}:* " + "; ".join(a.notes))
    source = {
        "occ_appraisal": t(lang, "source_occ"),
        "graph_elicits": t(lang, "source_graph"),
        "none": t(lang, "source_none"),
    }[turn.robot_emotion_source]
    emo = d.robot_emotion.id if d.robot_emotion else "-"
    parts.append(f"#### {t(lang, 'h_robot_emotion')}\n`{emo}` ({source})")

    hit_rows: list[list[object]] = []
    for pathway, hits in d.trace.pathways.items():
        for h in hits:
            path = " · ".join(f"{e.start.id} {e.type} {e.end.id}" for e in h.path)
            ev = ", ".join(f"{k}={v}" for k, v in h.evidence.items())
            hit_rows.append([pathway, h.via, h.strategy, f"{path} ({ev})" if ev else path])
    parts.append(
        f"#### {t(lang, 'h_pathways')}\n"
        + _table([t(lang, k) for k in ("col_pathway", "col_via", "col_strategy", "col_evidence")], hit_rows)
    )

    cands = ([d.chosen] if d.chosen else []) + d.alternatives
    cands.sort(key=lambda c: (c.rank is None, c.rank or 0, c.id))
    cand_rows: list[list[object]] = [[c.id, c.verdict, c.rank or "-", _reasons(c)] for c in cands]
    parts.append(
        f"#### {t(lang, 'h_candidates')}\n"
        + _table([t(lang, k) for k in ("col_strategy", "col_verdict", "col_rank", "col_reasons")], cand_rows)
    )

    if turn.selection:
        s = turn.selection
        by = t(lang, "chosen_by_llm") if s.chosen_by == "llm" else t(lang, "chosen_by_engine")
        parts.append(
            f"#### {t(lang, 'h_choice')}\n**`{s.strategy}`** ({by})  \n"
            f"{t(lang, 'shortlist_label')}: {', '.join(f'`{x}`' for x in s.shortlist)}  \n"
            f"{t(lang, 'engine_choice')}: `{s.engine_choice}`  \n"
            f"{t(lang, 'rationale')}: {s.rationale}"
        )
    else:
        parts.append(f"#### {t(lang, 'h_choice')}\n{t(lang, 'nothing_feasible')}")
    return "\n\n".join(parts)


def exchanges_json(turn: AgentTurn) -> list[dict[str, Any]]:
    return [json.loads(e.model_dump_json()) for e in turn.exchanges]


def comparison_markdown(turn: AgentTurn, baseline: AgentTurn, lang: str) -> str:
    def line(label: str, x: AgentTurn) -> str:
        emo = x.decision.robot_emotion.id if x.decision.robot_emotion else "-"
        chosen = x.strategy.id if x.strategy else "-"
        return f"| {label} | `{emo}` | `{chosen}` |"

    same = (turn.strategy.id if turn.strategy else None) == (baseline.strategy.id if baseline.strategy else None)
    head = f"| | {t(lang, 'h_robot_emotion')} | {t(lang, 'col_strategy')} |\n|---|---|---|"
    return "\n".join(
        [
            head,
            line(t(lang, "cmp_with"), turn),
            line(t(lang, "cmp_without"), baseline),
            "",
            t(lang, "cmp_same") if same else f"**{t(lang, 'cmp_diff')}**",
        ]
    )
