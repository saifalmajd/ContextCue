"""The three built-in demo scenarios, with a plain-text trace renderer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from contextcue.engine import Engine
from contextcue.models import Decision, Edge, WhatIf


@dataclass(frozen=True)
class Scenario:
    title: str
    story: str
    context: dict[str, Any]
    what_if: dict[str, Any] | None = None


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        title="1. The user is sad and asks for help",
        story="The user says they cannot manage the TV remote and sounds low.",
        context={
            "robot_id": "aria",
            "event": {"type": "user_requests_help"},
            "user_emotion": "sadness",
        },
    ),
    Scenario(
        title="2. The user declines an activity, and the robot respects it",
        story="Aria suggested gardening; the user says no, a little annoyed.",
        context={
            "robot_id": "aria",
            "event": {"type": "user_declines_activity", "target_activity": "gardening"},
            "user_emotion": "annoyance",
        },
    ),
    Scenario(
        title="3. The user is bored while the robot's battery is low",
        story="The user is bored in the afternoon; Aria's battery is low.",
        context={
            "robot_id": "aria",
            "event": {"type": "user_expresses_boredom"},
            "user_emotion": "boredom",
            "robot_states": ["low_battery"],
        },
        what_if={"robot_states": ["available"]},
    ),
)


def _edge(e: Edge) -> str:
    props = "".join(f" {k}={v}" for k, v in sorted(e.properties.items()))
    return f"({e.start.label}:{e.start.id})-[{e.type}{props}]->({e.end.label}:{e.end.id})"


def render(decision: Decision) -> str:
    """A readable text rendering of a decision and its trace."""
    t = decision.trace
    r = t.resolved
    lines: list[str] = []
    add = lines.append
    add(f"  status   : {decision.status}")
    if decision.chosen:
        c = decision.chosen
        add(f"  chosen   : {c.id} ({c.kind}) - {c.description}")
    for f in decision.caution_flags:
        add(f"  caution  : {f.detail}")
    add(f"  summary  : {decision.summary}")
    add("  resolved :")
    add(f"    event          {r.event.id} (context {r.event.context}, concerns {', '.join(r.event.concerns)})")
    if r.user_emotion:
        extra = f", expands to {', '.join(r.user_emotion.expanded_to)}" if r.user_emotion.expanded_to else ""
        add(f"    user emotion   {r.user_emotion.id} ({r.user_emotion.intensity}{extra})")
    if r.robot_emotion:
        add(f"    robot emotion  {r.robot_emotion.id} (from {r.robot_emotion.source})")
    add(f"    robot states   {', '.join(r.active_states) or '-'} (from {r.state_source})")
    if r.declined_activities:
        add(f"    declined       {', '.join(r.declined_activities)}")
    add("  pathway query results:")
    for name, hits in t.pathways.items():
        add(f"    ({name}) {len(hits)} hit(s)")
        for h in hits:
            add(f"      {h.strategy:28s} " + " ".join(_edge(e) for e in h.path))
    add("  feasibility:")
    for entry in t.feasibility:
        notes = "; ".join(f"{f.rule}: {f.detail}" for f in entry.firings) or "-"
        add(f"    {entry.strategy:28s} {entry.verdict:9s} {notes}")
    add("  ordering: " + " > ".join(k.split(" (")[0] for k in t.ordering.keys))
    for rank in t.ordering.ranked[:5]:
        add(
            f"    #{rank.rank} {rank.strategy:26s} caution={rank.caution_severity} "
            f"activity={'yes' if rank.targets_event_activity else 'no'} pathways={rank.pathway_count} "
            f"declined={rank.past_declines} direct_emotions={rank.direct_emotion_links} "
            f"goals={rank.concerned_goals_served}"
        )
    if len(t.ordering.ranked) > 5:
        add(f"    ... {len(t.ordering.ranked) - 5} more")
    return "\n".join(lines)


def render_what_if(w: WhatIf) -> str:
    d = w.diff
    out = [f"  what if {', '.join(w.changed_fields)} changed: {d.chosen_before} -> {d.chosen_after}"]
    if d.no_longer_excluded:
        out.append(f"    no longer excluded: {', '.join(d.no_longer_excluded)}")
    if d.newly_excluded:
        out.append(f"    newly excluded: {', '.join(d.newly_excluded)}")
    return "\n".join(out)


def run_demo(engine: Engine, out: Callable[[str], None] = print, *, as_json: bool = False) -> list[Decision]:
    """Run the three scenarios and print each decision with its trace."""
    decisions = []
    for s in SCENARIOS:
        d = engine.decide(s.context)
        decisions.append(d)
        if as_json:
            out(d.model_dump_json(indent=2))
            continue
        out("=" * 100)
        out(s.title)
        out(f"  story    : {s.story}")
        out(render(d))
        if s.what_if:
            out(render_what_if(engine.what_if(s.context, s.what_if)))
    return decisions
