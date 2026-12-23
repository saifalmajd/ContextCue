"""The decision engine: resolve, three pathway queries, union, filter, order.

The engine is a pure function of its input and of the graph it reads through a
:class:`~contextcue.store.base.GraphStore`: no clock, no randomness, no network
of its own, no LLM. The same context on the same graph snapshot always gives
the same :class:`~contextcue.models.Decision`, byte for byte.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from contextcue import feasibility
from contextcue._version import __version__
from contextcue.enrichment import record_experience, set_robot_state
from contextcue.models import (
    Candidate,
    Context,
    ContextChanges,
    Decision,
    DecisionDiff,
    Edge,
    ExperienceInput,
    ExperienceRecorded,
    Explanation,
    FeasibilityEntry,
    JudgeVerdict,
    NodeRef,
    Ordering,
    PathwayHit,
    RankEntry,
    Resolved,
    ResolvedEmotion,
    ResolvedEvent,
    ResolvedRobot,
    RobotStateResult,
    RobotStateUpdate,
    RuleFiring,
    Trace,
    WhatIf,
)
from contextcue.store.base import GraphStore, StrategyRecord, UnknownEntityError

#: The event type whose ``target_activity`` the user has just declined.
DECLINE_EVENT_TYPE = "user_declines_activity"

#: The stable ordering that replaces the paper's uniform random draw.
ORDERING_KEYS = [
    "caution_severity asc (0 none, 1 partial or dislike, 2 significant)",
    "targets_event_activity desc (the strategy acts on the activity the event is about)",
    "support desc (pathway_count minus past_declines: each time the user declined the strategy in a past"
    " experience in the same context cancels one pathway)",
    "direct_emotion_links desc (0-2: the user's emotion MANAGES it, the robot's emotion MOTIVATES it, with no hop)",
    "concerned_goals_served desc (goals the event concerns that the strategy serves)",
    "strategy id asc",
]

#: A caller-side judge: it sees one feasible candidate at a time, in rank order,
#: and can only approve or veto it. It cannot add candidates.
Judge = Callable[[Context, Candidate], JudgeVerdict | bool]

_PATHWAY_OF = {
    "user_emotion": "emotion",
    "robot_emotion": "emotion",
    "interest": "interest",
    "experience": "experience",
}
_PATHWAY_ORDER = ("emotion", "interest", "experience")


def _node(label: str, ident: str) -> NodeRef:
    return NodeRef(label=label, id=ident)


def _edge(a: NodeRef, rtype: str, b: NodeRef, **props: str) -> Edge:
    return Edge(start=a, type=rtype, end=b, properties=props)


def _as_context(context: Context | Mapping[str, Any]) -> Context:
    return context if isinstance(context, Context) else Context.model_validate(context)


@dataclass(frozen=True)
class _Run:
    """Everything one decision computed, before the judge step."""

    context: Context
    resolved: Resolved
    hits: dict[str, list[PathwayHit]]
    union: list[str]
    candidates: dict[str, Candidate]
    feasibility: list[FeasibilityEntry]
    ranked: list[RankEntry]


class Engine:
    """Decide, explain and ask what-if over one knowledge graph."""

    def __init__(self, store: GraphStore) -> None:
        self.store = store

    # ------------------------------------------------------------------ public API

    def decide(self, context: Context | Mapping[str, Any], *, judge: Judge | None = None) -> Decision:
        """Choose a communication strategy for ``context``.

        Raises :class:`~contextcue.store.base.UnknownEntityError` when an id in
        the context is not in the graph, and ``pydantic.ValidationError`` when
        the context does not fit the schema.
        """
        ctx = _as_context(context)
        with self.store.snapshot():
            run = self._run(ctx)
        return self._decision(run, judge)

    def explain(self, context: Context | Mapping[str, Any], strategy_id: str) -> Explanation:
        """Why (or why not) ``strategy_id`` for this context."""
        ctx = _as_context(context)
        with self.store.snapshot():
            if not self.store.existing_ids("CommunicationStrategy", [strategy_id]):
                raise UnknownEntityError("CommunicationStrategy", strategy_id)
            run = self._run(ctx)
        decision = self._decision(run, None)
        chosen = decision.chosen.id if decision.chosen else None
        hits = [h for p in _PATHWAY_ORDER for h in run.hits[p] if h.strategy == strategy_id]
        cand = run.candidates.get(strategy_id)
        if cand is None:
            status, rank, firings = "not_a_candidate", None, []
            summary = _why_not_candidate(strategy_id, run.resolved)
        else:
            firings = list(cand.exclusions) + list(cand.cautions)
            rank = cand.rank
            if strategy_id == chosen:
                status = "chosen"
            elif cand.verdict == "excluded":
                status = "excluded"
            else:
                status = "ranked"
            summary = _describe(cand, status, chosen)
        return Explanation(
            strategy=strategy_id,
            status=status,
            rank=rank,
            hits=hits,
            firings=firings,
            summary=summary,
            decision_status=decision.status,
            chosen=chosen,
        )

    def what_if(self, context: Context | Mapping[str, Any], changes: ContextChanges | Mapping[str, Any]) -> WhatIf:
        """Decide for the context and for the context with ``changes``; write nothing."""
        ctx = _as_context(context)
        ch = changes if isinstance(changes, ContextChanges) else ContextChanges.model_validate(changes)
        update = ch.model_dump(exclude_unset=True)
        hypo = Context.model_validate({**ctx.model_dump(), **update})
        before, after = self.decide(ctx), self.decide(hypo)

        def status(d: Decision) -> dict[str, str]:
            out: dict[str, str] = {c.id: c.verdict for c in d.alternatives}
            if d.chosen:
                out[d.chosen.id] = d.chosen.verdict
            return out

        b, a = status(before), status(after)
        return WhatIf(
            baseline=before,
            hypothetical=after,
            changed_fields=sorted(update),
            diff=DecisionDiff(
                chosen_before=before.chosen.id if before.chosen else None,
                chosen_after=after.chosen.id if after.chosen else None,
                chosen_changed=(before.chosen.id if before.chosen else None)
                != (after.chosen.id if after.chosen else None),
                newly_excluded=sorted(
                    s for s, v in a.items() if v == "excluded" and b.get(s) not in (None, "excluded")
                ),
                no_longer_excluded=sorted(s for s, v in a.items() if v != "excluded" and b.get(s) == "excluded"),
                added_candidates=sorted(set(a) - set(b)),
                removed_candidates=sorted(set(b) - set(a)),
            ),
        )

    def record_experience(self, experience: ExperienceInput | Mapping[str, Any]) -> ExperienceRecorded:
        """Archive a finished interaction as an Experience node (enrichment)."""
        exp = experience if isinstance(experience, ExperienceInput) else ExperienceInput.model_validate(experience)
        return record_experience(self.store, exp)

    def set_robot_state(self, update: RobotStateUpdate | Mapping[str, Any]) -> RobotStateResult:
        """Replace the robot's active states (enrichment)."""
        upd = update if isinstance(update, RobotStateUpdate) else RobotStateUpdate.model_validate(update)
        return set_robot_state(self.store, upd)

    # ------------------------------------------------------------------ steps

    def _emotion(self, emotion_id: str, source: str) -> ResolvedEmotion:
        rec = self.store.get_emotion(emotion_id)
        if rec is None:
            raise UnknownEntityError("Emotion", emotion_id)
        family = self.store.emotion_family(emotion_id)
        return ResolvedEmotion(
            id=rec.id,
            intensity=rec.intensity,
            kind=rec.kind,
            source=source,
            expanded_to=sorted(e for _, e in family),
        )

    def _resolve(self, ctx: Context) -> tuple[Resolved, Any]:
        store = self.store
        robot = store.get_robot(ctx.robot_id)
        if robot is None:
            raise UnknownEntityError("Robot", ctx.robot_id)
        event = store.get_event(ctx.event.type)
        if event is None:
            raise UnknownEntityError("Event", ctx.event.type)

        user_emotion = self._emotion(ctx.user_emotion, "context") if ctx.user_emotion else None
        if ctx.robot_emotion:
            robot_emotion: ResolvedEmotion | None = self._emotion(ctx.robot_emotion, "context")
        elif event.elicits:
            robot_emotion = self._emotion(event.elicits, "appraisal")
        else:
            robot_emotion = None

        if ctx.robot_states is not None:
            known = store.existing_ids("RobotState", ctx.robot_states)
            missing = sorted(set(ctx.robot_states) - set(known))
            if missing:
                raise UnknownEntityError("RobotState", missing[0])
            states, state_source = list(ctx.robot_states), "context"
        else:
            states, state_source = list(robot.states), "graph"

        if ctx.active_interests is not None:
            known = store.existing_ids("Interest", ctx.active_interests)
            missing = sorted(set(ctx.active_interests) - set(known))
            if missing:
                raise UnknownEntityError("Interest", missing[0])

        declined = set(ctx.declined_activities)
        if ctx.event.type == DECLINE_EVENT_TYPE and ctx.event.target_activity:
            declined.add(ctx.event.target_activity)

        resolved_event = ResolvedEvent(
            id=event.id,
            name=event.name,
            actor=event.actor,
            context=ctx.event.context or event.default_context,
            context_source="context" if ctx.event.context else "default",
            target_activity=ctx.event.target_activity,
            concerns=list(event.concerns),
        )
        resolved = Resolved(
            robot=ResolvedRobot(
                id=robot.id,
                name=robot.name,
                role=robot.role,
                personality=robot.personality,
                capabilities=list(robot.capabilities),
            ),
            event=resolved_event,
            user_emotion=user_emotion,
            robot_emotion=robot_emotion,
            active_states=sorted(states),
            state_source=state_source,
            triggering_interests=[],
            interest_source="graph" if ctx.active_interests is None else "context",
            declined_activities=sorted(declined),
            user_preferences=list(ctx.user_preferences),
        )
        return resolved, robot

    def _pathways(self, resolved: Resolved, interests: list[str] | None = None) -> dict[str, list[PathwayHit]]:
        store, robot_id = self.store, resolved.robot.id
        robot_ref = _node("Robot", robot_id)
        out: dict[str, list[PathwayHit]] = {p: [] for p in _PATHWAY_ORDER}

        # (i) emotion-based
        user = resolved.user_emotion.id if resolved.user_emotion else None
        robot_emotion = resolved.robot_emotion
        for h in store.query_emotion_pathway(user, robot_emotion.id if robot_emotion else None):
            s = _node("CommunicationStrategy", h.strategy)
            root, matched = _node("Emotion", h.root), _node("Emotion", h.matched)
            path: list[Edge] = []
            if h.via == "robot_emotion" and robot_emotion and robot_emotion.source == "appraisal":
                path.append(_edge(_node("Event", resolved.event.id), "ELICITS", root))
            if h.hop:
                path.append(_edge(root, h.hop, matched))
            if h.via == "user_emotion":
                path.append(_edge(s, "MANAGES", matched))
            else:
                path.append(_edge(matched, "MOTIVATES", s))
            out["emotion"].append(PathwayHit(pathway="emotion", via=h.via, strategy=h.strategy, path=path))

        # (ii) interest-based
        for ih in store.query_interest_pathway(robot_id, interests):
            i = _node("Interest", ih.interest)
            out["interest"].append(
                PathwayHit(
                    pathway="interest",
                    via="interest",
                    strategy=ih.strategy,
                    path=[
                        _edge(robot_ref, "HAS_INTEREST", i),
                        _edge(i, "TRIGGERS", _node("CommunicationStrategy", ih.strategy)),
                    ],
                )
            )

        # (iii) experience/context-based
        for xh in store.query_experience_pathway(robot_id, resolved.event.context):
            x = _node("Experience", xh.experience)
            path = [_edge(robot_ref, "HAS_EXPERIENCE", x)]
            if xh.event:
                path.append(_edge(x, "OF_EVENT", _node("Event", xh.event)))
            path.append(_edge(x, "USED_STRATEGY", _node("CommunicationStrategy", xh.strategy)))
            out["experience"].append(
                PathwayHit(
                    pathway="experience",
                    via="experience",
                    strategy=xh.strategy,
                    path=path,
                    evidence={"context": xh.context, "outcome": xh.outcome},
                )
            )

        def key(h: PathwayHit) -> tuple[str, str, tuple[str, ...]]:
            return (h.strategy, h.via, tuple(f"{e.start.id}>{e.type}>{e.end.id}" for e in h.path))

        return {p: sorted(hits, key=key) for p, hits in out.items()}

    def _run(self, ctx: Context) -> _Run:
        resolved, robot = self._resolve(ctx)
        hits = self._pathways(resolved, ctx.active_interests)
        interests = sorted({h.path[0].end.id for h in hits["interest"]})
        resolved = resolved.model_copy(update={"triggering_interests": interests})

        union = sorted({h.strategy for p in _PATHWAY_ORDER for h in hits[p]})
        strategies = self.store.get_strategies(union)
        limits_by: dict[str, list[Any]] = defaultdict(list)
        for lim in self.store.query_limits(resolved.active_states, union):
            limits_by[lim.strategy].append(lim)

        pathways_by: dict[str, set[str]] = defaultdict(set)
        for p in _PATHWAY_ORDER:
            for h in hits[p]:
                pathways_by[h.strategy].add(p)

        concerns = set(resolved.event.concerns)
        entries: list[FeasibilityEntry] = []
        prelim: dict[str, tuple[StrategyRecord, list[RuleFiring], list[str]]] = {}
        for sid in union:
            rec = strategies[sid]
            firings = feasibility.evaluate(
                rec,
                robot=robot,
                limits=limits_by.get(sid, []),
                declined=resolved.declined_activities,
                preferences=resolved.user_preferences,
            )
            entries.append(FeasibilityEntry(strategy=sid, verdict=feasibility.verdict(firings), firings=firings))
            prelim[sid] = (rec, firings, sorted(concerns & set(rec.serves)))

        declines = self.store.count_declines(robot.id, resolved.event.context, union)
        direct: dict[str, set[str]] = defaultdict(set)
        emotion_of = {
            "user_emotion": resolved.user_emotion.id if resolved.user_emotion else None,
            "robot_emotion": resolved.robot_emotion.id if resolved.robot_emotion else None,
        }
        for h in hits["emotion"]:
            link = h.path[-1]  # strategy MANAGES emotion, or emotion MOTIVATES strategy
            matched = link.end.id if link.type == "MANAGES" else link.start.id
            if matched == emotion_of.get(h.via):
                direct[h.strategy].add(h.via)
        event_activity = resolved.event.target_activity

        def keys(sid: str) -> RankEntry:
            rec, firings, goals = prelim[sid]
            return RankEntry(
                strategy=sid,
                rank=0,
                caution_severity=feasibility.caution_severity(firings),
                past_declines=declines.get(sid, 0),
                targets_event_activity=bool(event_activity) and rec.target_activity == event_activity,
                pathway_count=len(pathways_by[sid]),
                support=len(pathways_by[sid]) - declines.get(sid, 0),
                direct_emotion_links=len(direct[sid]),
                concerned_goals_served=len(goals),
            )

        def sort_key(k: RankEntry) -> tuple[int, int, int, int, int, str]:
            return (
                k.caution_severity,
                -int(k.targets_event_activity),
                -k.support,
                -k.direct_emotion_links,
                -k.concerned_goals_served,
                k.strategy,
            )

        feasible = sorted((keys(e.strategy) for e in entries if e.verdict != "excluded"), key=sort_key)
        ranked = [k.model_copy(update={"rank": i}) for i, k in enumerate(feasible, start=1)]
        rank_of = {r.strategy: r.rank for r in ranked}

        candidates: dict[str, Candidate] = {}
        for entry in entries:
            rec, firings, goals = prelim[entry.strategy]
            candidates[entry.strategy] = Candidate(
                id=rec.id,
                name=rec.name,
                description=rec.description,
                kind=rec.kind,
                focus=rec.focus,
                type=rec.type,
                target_activity=rec.target_activity,
                verdict=entry.verdict,
                rank=rank_of.get(rec.id),
                pathways=[p for p in _PATHWAY_ORDER if p in pathways_by[rec.id]],
                concerned_goals_served=goals,
                cautions=[f for f in firings if f.effect == "caution"],
                exclusions=[f for f in firings if f.effect == "exclude"],
            )
        return _Run(ctx, resolved, hits, union, candidates, entries, ranked)

    def _decision(self, run: _Run, judge: Judge | None) -> Decision:
        verdicts: list[JudgeVerdict] | None = None
        chosen: Candidate | None = None
        ranked_ids = [r.strategy for r in run.ranked]
        if judge is None:
            chosen = run.candidates[ranked_ids[0]] if ranked_ids else None
        else:
            verdicts = []
            for sid in ranked_ids:
                raw = judge(run.context, run.candidates[sid])
                v = raw if isinstance(raw, JudgeVerdict) else JudgeVerdict(strategy=sid, approved=bool(raw))
                if v.strategy != sid:
                    raise ValueError(f"judge answered for {v.strategy!r} when asked about {sid!r}")
                verdicts.append(v)
                if v.approved:
                    chosen = run.candidates[sid]
                    break

        if chosen is not None:
            status = "selected"
        elif ranked_ids:
            status = "all_vetoed"
        else:
            status = "no_feasible_strategy"

        excluded = sorted(s for s, c in run.candidates.items() if c.verdict == "excluded")
        alternatives = [run.candidates[s] for s in ranked_ids if not chosen or s != chosen.id]
        alternatives += [run.candidates[s] for s in excluded]

        trace = Trace(
            engine_version=__version__,
            inputs=run.context,
            resolved=run.resolved,
            pathways=run.hits,
            union=run.union,
            feasibility=run.feasibility,
            ordering=Ordering(keys=ORDERING_KEYS, ranked=run.ranked),
            judge=verdicts,
        )
        return Decision(
            status=status,
            chosen=chosen,
            caution_flags=list(chosen.cautions) if chosen else [],
            robot_emotion=run.resolved.robot_emotion,
            alternatives=alternatives,
            summary=_summary(status, chosen, len(ranked_ids), len(excluded)),
            trace=trace,
        )


# --------------------------------------------------------------------------- text


def _summary(status: str, chosen: Candidate | None, n_feasible: int, n_excluded: int) -> str:
    if status == "no_feasible_strategy":
        return f"No feasible strategy: all {n_excluded} candidates were excluded, so the robot makes no suggestion."
    if status == "all_vetoed":
        return f"The judge vetoed all {n_feasible} feasible candidates; no strategy was chosen."
    assert chosen is not None
    pathways = " and ".join(chosen.pathways)
    goals = ", ".join(chosen.concerned_goals_served) or "none"
    cautions = "; caution: " + "; ".join(f.detail for f in chosen.cautions) if chosen.cautions else "; no cautions"
    return (
        f"Chose {chosen.id} (rank {chosen.rank} of {n_feasible} feasible, {n_excluded} excluded): "
        f"proposed by the {pathways} pathway{'s' if len(chosen.pathways) > 1 else ''}; "
        f"serves the event's goals: {goals}{cautions}."
    )


def _describe(cand: Candidate, status: str, chosen: str | None) -> str:
    via = " and ".join(cand.pathways)
    if status == "chosen":
        return f"{cand.id} was chosen: rank 1, proposed by the {via} pathway(s)."
    if status == "excluded":
        reasons = "; ".join(f.detail for f in cand.exclusions)
        return f"{cand.id} was proposed by the {via} pathway(s) but excluded: {reasons}."
    cautions = "; ".join(f.detail for f in cand.cautions)
    return (
        f"{cand.id} is feasible but ranked {cand.rank} behind {chosen}"
        + (f" (caution: {cautions})" if cautions else "")
        + f"; proposed by the {via} pathway(s), serving {len(cand.concerned_goals_served)} of the event's goals."
    )


def _why_not_candidate(strategy_id: str, r: Resolved) -> str:
    parts = []
    parts.append(
        f"it does not manage the user's emotion ({r.user_emotion.id})"
        if r.user_emotion
        else "no user emotion was given"
    )
    parts.append(
        f"it is not motivated by the robot's emotion ({r.robot_emotion.id})"
        if r.robot_emotion
        else "the robot has no emotion for this event"
    )
    parts.append("no active interest triggers it")
    parts.append(f"it was not accepted in a past {r.event.context} experience")
    return f"No pathway proposed {strategy_id}: " + "; ".join(parts) + "."
