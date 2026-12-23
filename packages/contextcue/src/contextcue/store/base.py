"""The storage interface. The engine talks to the graph only through it.

A store answers a fixed set of read queries (the three pathways, lookups and
constraint edges) and two enrichment writes. It never exposes raw queries, so
callers cannot reach the database directly. Every list a store returns is sorted.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from contextcue.graph import GraphDocument


class UnknownEntityError(LookupError):
    """An id in the input does not exist in the graph (or has the wrong type)."""

    def __init__(self, label: str, ident: str) -> None:
        self.label = label
        self.ident = ident
        super().__init__(f"unknown {label}: {ident!r}")


class StoreNotEmptyError(RuntimeError):
    """Refusing to load a seed over a graph that already holds data."""


@dataclass(frozen=True)
class RobotRecord:
    id: str
    name: str
    role: str
    personality: str
    capabilities: tuple[str, ...]
    states: tuple[str, ...]


@dataclass(frozen=True)
class EventRecord:
    id: str
    name: str
    actor: str
    default_context: str
    elicits: str | None
    concerns: tuple[str, ...]


@dataclass(frozen=True)
class EmotionRecord:
    id: str
    intensity: str
    kind: str


@dataclass(frozen=True)
class StrategyRecord:
    id: str
    name: str
    description: str
    kind: str
    focus: str
    type: str
    target_activity: str | None
    required_capabilities: tuple[str, ...]
    serves: tuple[str, ...]


@dataclass(frozen=True)
class EmotionHit:
    """(i) Emotion pathway result.

    ``root`` is the queried emotion; ``matched`` is the emotion the strategy is
    linked to, either ``root`` itself or one hop away through ``hop``
    (INTENSITY_OF or COMPOSED_OF).
    """

    via: Literal["user_emotion", "robot_emotion"]
    root: str
    matched: str
    hop: str | None
    strategy: str


@dataclass(frozen=True)
class InterestHit:
    """(ii) Interest pathway result."""

    interest: str
    strategy: str


@dataclass(frozen=True)
class ExperienceHit:
    """(iii) Experience/context pathway result."""

    experience: str
    event: str | None
    strategy: str
    context: str
    outcome: str


@dataclass(frozen=True)
class LimitRecord:
    state: str
    strategy: str
    level: str


@dataclass(frozen=True)
class NewExperience:
    id: str
    robot_id: str
    event_type: str
    strategy_id: str
    description: str
    context: str
    outcome: str
    emotional_load: str
    observed_at: str | None


@runtime_checkable
class GraphStore(Protocol):
    """What the engine needs from a knowledge graph."""

    def snapshot(self) -> AbstractContextManager[None]:
        """Reads made inside see one consistent state of the graph."""
        ...

    # lookups
    def get_robot(self, robot_id: str) -> RobotRecord | None: ...
    def get_event(self, event_id: str) -> EventRecord | None: ...
    def get_emotion(self, emotion_id: str) -> EmotionRecord | None: ...
    def get_strategies(self, ids: list[str]) -> dict[str, StrategyRecord]: ...
    def existing_ids(self, label: str, ids: list[str]) -> list[str]: ...
    def emotion_family(self, emotion_id: str) -> list[tuple[str, str]]:
        """Emotions one hop away: ``(relationship type, basic emotion id)``."""
        ...

    # the three pathway queries
    def query_emotion_pathway(self, user_emotion: str | None, robot_emotion: str | None) -> list[EmotionHit]: ...
    def query_interest_pathway(self, robot_id: str, interest_ids: list[str] | None = None) -> list[InterestHit]:
        """Strategies triggered by the robot's interests: the active ones, or exactly ``interest_ids`` if given."""
        ...

    def query_experience_pathway(self, robot_id: str, context: str) -> list[ExperienceHit]: ...

    def count_declines(self, robot_id: str, context: str, strategy_ids: list[str]) -> dict[str, int]:
        """How often the user declined each strategy in a past experience of the robot in ``context``.

        Strategies never declined are left out.
        """
        ...

    # feasibility constraints
    def query_limits(self, state_ids: list[str], strategy_ids: list[str]) -> list[LimitRecord]: ...

    # enrichment
    def add_experience(self, exp: NewExperience) -> bool:
        """Create the experience; return False if one with this id exists already."""
        ...

    def set_robot_states(self, robot_id: str, state_ids: list[str]) -> list[str]:
        """Replace the robot's IN_STATE edges; return the previous state ids."""
        ...

    # administration (used by the seed command and tests, never by the engine)
    def load(self, doc: GraphDocument, *, reset: bool = False) -> None: ...
    def counts(self) -> dict[str, int]: ...
    def close(self) -> None: ...
