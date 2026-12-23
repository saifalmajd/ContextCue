"""Typed inputs and outputs of the engine (pydantic v2).

Inputs are normalised on construction: lists are de-duplicated and sorted, so two
contexts that mean the same thing produce the same decision bytes.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from contextcue.vocabulary import (
    Activity,
    EmotionalLoad,
    EventContext,
    Outcome,
    PreferenceStrength,
    StrategyKind,
)

SCHEMA_VERSION = "1"

Pathway = Literal["emotion", "interest", "experience"]
Via = Literal["user_emotion", "robot_emotion", "interest", "experience"]
Rule = Literal["maladaptive", "missing_capability", "state_limit", "right_to_decline", "user_preference"]
Verdict = Literal["feasible", "caution", "excluded"]

_ID = r"^[a-z][a-z0-9_]*$"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def canonical_json(data: Any) -> str:
    """Canonical JSON: sorted keys, no extra whitespace, UTF-8 kept as is."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sorted_unique(values: list[Any] | None) -> list[Any] | None:
    if values is None:
        return None
    return sorted(set(values))


# --------------------------------------------------------------------------- inputs


class UserPreference(_Model):
    """A user preference about an activity or a kind of strategy.

    ``avoid`` hard-excludes matching strategies; ``dislike`` keeps them with a
    caution flag. Give exactly one of ``activity`` and ``strategy_kind``.
    """

    activity: Activity | None = None
    strategy_kind: StrategyKind | None = None
    strength: PreferenceStrength

    @model_validator(mode="after")
    def _one_target(self) -> UserPreference:
        if (self.activity is None) == (self.strategy_kind is None):
            raise ValueError("give exactly one of 'activity' and 'strategy_kind'")
        return self

    def sort_key(self) -> tuple[str, str, str]:
        return (self.activity or "", self.strategy_kind or "", self.strength)


class EventInput(_Model):
    """What the robot observed."""

    type: str = Field(pattern=_ID, description="Id of an Event in the graph, e.g. 'user_requests_help'.")
    context: EventContext | None = Field(
        default=None, description="Situational context; defaults to the event's default_context."
    )
    target_activity: Activity | None = Field(
        default=None, description="The activity the event is about, e.g. the activity the user declined."
    )


class Context(_Model):
    """Everything ``decide`` needs. The engine reads nothing else."""

    robot_id: str = Field(pattern=_ID, description="Id of the Robot in the graph.")
    event: EventInput
    user_emotion: str | None = Field(
        default=None, pattern=_ID, description="The user's detected emotion: one of the 32 Plutchik emotions."
    )
    robot_emotion: str | None = Field(
        default=None,
        pattern=_ID,
        description="The robot's own emotion. Omit it to derive it from the event (OCC appraisal, ELICITS).",
    )
    robot_states: list[str] | None = Field(
        default=None,
        description="Active RobotState ids. Omit to use the robot's stored state (IN_STATE).",
    )
    active_interests: list[str] | None = Field(
        default=None,
        description="Interest ids to treat as active for this decision, e.g. from a profile preset. "
        "Omit to use the robot's interests as stored (HAS_INTEREST, active flag).",
    )
    declined_activities: list[Activity] = Field(
        default_factory=list,
        description="Activities the user has declined in this interaction (right to decline).",
    )
    user_preferences: list[UserPreference] = Field(default_factory=list)

    @field_validator("robot_states", "active_interests")
    @classmethod
    def _states(cls, v: list[str] | None) -> list[str] | None:
        return _sorted_unique(v)

    @field_validator("declined_activities")
    @classmethod
    def _declined(cls, v: list[Activity]) -> list[Activity]:
        return sorted(set(v))

    @field_validator("user_preferences")
    @classmethod
    def _prefs(cls, v: list[UserPreference]) -> list[UserPreference]:
        unique = {p.sort_key(): p for p in v}
        return [unique[k] for k in sorted(unique)]


class ContextChanges(_Model):
    """Fields to change for a what-if question. Fields left out keep their value."""

    event: EventInput | None = None
    user_emotion: str | None = Field(default=None, pattern=_ID)
    robot_emotion: str | None = Field(default=None, pattern=_ID)
    robot_states: list[str] | None = None
    active_interests: list[str] | None = None
    declined_activities: list[Activity] | None = None
    user_preferences: list[UserPreference] | None = None


class ExperienceInput(_Model):
    """A finished interaction, archived as an Experience node."""

    robot_id: str = Field(pattern=_ID)
    event_type: str = Field(pattern=_ID)
    strategy_id: str = Field(pattern=_ID)
    outcome: Outcome
    emotional_load: EmotionalLoad
    description: str = Field(min_length=1, max_length=500)
    context: EventContext | None = Field(default=None, description="Defaults to the event's default_context.")
    observed_at: str | None = Field(default=None, description="ISO-8601 time, supplied by the caller.")
    id: str | None = Field(
        default=None,
        pattern=_ID,
        description="Omit to derive a stable id from the content; recording the same experience twice is a no-op.",
    )

    @field_validator("observed_at")
    @classmethod
    def _iso(cls, v: str | None) -> str | None:
        if v is not None:
            datetime.fromisoformat(v.replace("Z", "+00:00"))
        return v


class RobotStateUpdate(_Model):
    """Replace the robot's active states."""

    robot_id: str = Field(pattern=_ID)
    states: list[str] = Field(description="The complete set of active RobotState ids.")

    @field_validator("states")
    @classmethod
    def _states(cls, v: list[str]) -> list[str]:
        return sorted(set(v))


# --------------------------------------------------------------------------- trace


class NodeRef(_Model):
    label: str
    id: str


class Edge(_Model):
    start: NodeRef
    type: str
    end: NodeRef
    properties: dict[str, str] = Field(default_factory=dict)


class PathwayHit(_Model):
    """One query result: a strategy and the graph path that produced it."""

    pathway: Pathway
    via: Via
    strategy: str
    path: list[Edge]
    evidence: dict[str, str] = Field(default_factory=dict)


class RuleFiring(_Model):
    """A feasibility rule that fired for a strategy."""

    rule: Rule
    effect: Literal["exclude", "caution"]
    level: str | None = None
    source: NodeRef | None = None
    detail: str


class ResolvedEmotion(_Model):
    id: str
    intensity: str
    kind: str
    source: Literal["context", "appraisal"]
    expanded_to: list[str] = Field(
        default_factory=list, description="Basic emotions reached one hop away (intensity variant or dyad)."
    )


class ResolvedRobot(_Model):
    id: str
    name: str
    role: str
    personality: str
    capabilities: list[str]


class ResolvedEvent(_Model):
    id: str
    name: str
    actor: str
    context: str
    context_source: Literal["context", "default"]
    target_activity: str | None
    concerns: list[str]


class Resolved(_Model):
    robot: ResolvedRobot
    event: ResolvedEvent
    user_emotion: ResolvedEmotion | None
    robot_emotion: ResolvedEmotion | None
    active_states: list[str]
    state_source: Literal["context", "graph"]
    triggering_interests: list[str] = Field(description="Active interests that triggered a strategy.")
    interest_source: Literal["context", "graph"] = Field(
        default="graph", description="Whether the active interests came from the context or the graph."
    )
    declined_activities: list[str]
    user_preferences: list[UserPreference]


class FeasibilityEntry(_Model):
    strategy: str
    verdict: Verdict
    firings: list[RuleFiring]


class RankEntry(_Model):
    strategy: str
    rank: int
    caution_severity: int
    pathway_count: int
    concerned_goals_served: int
    past_declines: int = Field(default=0, description="Times the user declined it in a past experience, same context.")
    support: int = Field(default=0, description="pathway_count minus past_declines.")
    targets_event_activity: bool = Field(default=False, description="It acts on the activity the event is about.")
    direct_emotion_links: int = Field(
        default=0, description="0-2: the user's emotion MANAGES it and the robot's emotion MOTIVATES it, with no hop."
    )


class Ordering(_Model):
    keys: list[str]
    ranked: list[RankEntry]


class JudgeVerdict(_Model):
    """A caller-side judge's verdict on one candidate. A judge can only veto."""

    strategy: str
    approved: bool
    note: str = ""


class Trace(_Model):
    engine_version: str
    inputs: Context
    resolved: Resolved
    pathways: dict[str, list[PathwayHit]]
    union: list[str]
    feasibility: list[FeasibilityEntry]
    ordering: Ordering
    judge: list[JudgeVerdict] | None = None


# --------------------------------------------------------------------------- outputs


class Candidate(_Model):
    """A strategy that one of the pathways proposed, with its verdict."""

    id: str
    name: str
    description: str
    kind: str
    focus: str
    type: str
    target_activity: str | None
    verdict: Verdict
    rank: int | None = Field(description="1-based rank among feasible strategies; null when excluded.")
    pathways: list[Pathway]
    concerned_goals_served: list[str]
    cautions: list[RuleFiring]
    exclusions: list[RuleFiring]


class Decision(_Model):
    """The engine's answer: which strategy, why, and what else was considered."""

    schema_version: str = SCHEMA_VERSION
    status: Literal["selected", "no_feasible_strategy", "all_vetoed"]
    chosen: Candidate | None
    caution_flags: list[RuleFiring]
    robot_emotion: ResolvedEmotion | None
    alternatives: list[Candidate]
    summary: str
    trace: Trace

    def to_json(self) -> str:
        """Canonical JSON. The same context on the same graph gives the same bytes."""
        return canonical_json(self.model_dump(mode="json"))


class Explanation(_Model):
    """Why, or why not, one strategy for a context."""

    strategy: str
    status: Literal["chosen", "ranked", "excluded", "not_a_candidate"]
    rank: int | None
    hits: list[PathwayHit]
    firings: list[RuleFiring]
    summary: str
    decision_status: str
    chosen: str | None


class DecisionDiff(_Model):
    chosen_before: str | None
    chosen_after: str | None
    chosen_changed: bool
    newly_excluded: list[str]
    no_longer_excluded: list[str]
    added_candidates: list[str]
    removed_candidates: list[str]


class WhatIf(_Model):
    """A hypothetical decision next to the baseline. Nothing is written."""

    baseline: Decision
    hypothetical: Decision
    changed_fields: list[str]
    diff: DecisionDiff


class ExperienceRecorded(_Model):
    id: str
    created: bool
    robot_id: str
    event_type: str
    strategy_id: str
    context: str
    outcome: str


class RobotStateResult(_Model):
    robot_id: str
    previous: list[str]
    states: list[str]
