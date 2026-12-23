"""What the agent layer knows about the robot that the engine's store does not expose.

The engine reads the graph through :class:`~contextcue.store.base.GraphStore`,
which has no call for listing goals with their priority or the event catalogue.
The agent needs both to build its prompts and to appraise events, so they live
here, filled from the synthetic seed by default. The robot's standards are new:
the ontology has no Standard class yet (see ``docs/agent.md``).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from contextcue.agent.appraisal import DEFAULT_STANDARDS, Standard
from contextcue.vocabulary import Activity


class GoalInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    priority: str
    description: str = ""


class EventInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    actor: str
    default_context: str
    concerns: list[str] = Field(default_factory=list, description="Goals the event bears on (CONCERNS).")


class AgentConfig(BaseModel):
    """Robot profile, catalogues and settings of the agent layer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    robot_id: str = "aria"
    robot_name: str = "Aria"
    language: str = Field(default="English", description="Language of the robot's replies, e.g. 'Italian'.")
    goals: list[GoalInfo]
    standards: list[Standard] = Field(default_factory=lambda: list(DEFAULT_STANDARDS))
    events: list[EventInfo]
    emotions: list[str] = Field(description="Ids of the emotions in the graph: Plutchik's 32.")
    activities: list[str] = Field(default_factory=lambda: [a.value for a in Activity])

    @property
    def goal_priorities(self) -> dict[str, str]:
        return {g.id: g.priority for g in self.goals}

    @property
    def event_ids(self) -> list[str]:
        return [e.id for e in self.events]

    @classmethod
    def from_seed(cls, **overrides: object) -> AgentConfig:
        """The configuration matching the synthetic seed (robot Aria)."""
        from contextcue.seed import EVENTS, GOALS, ROBOT_ID, ROBOTS, seed_dataset

        dataset = seed_dataset()
        concerns: dict[str, list[str]] = {}
        for rel in dataset.relationships:
            if rel[0] == "CONCERNS":
                concerns.setdefault(rel[1], []).append(rel[2])
        robot = next(r for r in ROBOTS if r["id"] == ROBOT_ID)
        data: dict[str, object] = {
            "robot_id": ROBOT_ID,
            "robot_name": robot["name"],
            "goals": [GoalInfo(**g) for g in GOALS],
            "events": [EventInfo(**e, concerns=sorted(concerns.get(e["id"], []))) for e in EVENTS],
            "emotions": [e["id"] for e in dataset.individuals["Emotion"]],
        }
        data.update(overrides)
        return cls.model_validate(data)
