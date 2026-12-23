"""The agent layer: an LLM and the OCC model on top of the ContextCue engine.

The core engine is deterministic and has no language layer. This package adds
what sits around it in a running robot:

- reading the situation from what the user says (LLM);
- appraising it with the OCC rules to get the robot's emotion (deterministic);
- taking the engine's first-ranked strategy, so the knowledge-based system decides;
- writing the robot's reply and an explanation grounded in the trace (LLM).

The core never imports this package (``tests/test_package.py`` checks it).

    >>> from contextcue import Engine, MemoryStore
    >>> from contextcue.agent import Agent
    >>> agent = Agent(Engine(MemoryStore.from_seed()))          # no LLM: structured input only
    >>> turn = agent.decide({"type": "user_missed_medication"}, {
    ...     "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
    ...     "prospect": "future", "likelihood": "medium"})
    >>> turn.appraisal.dominant.type, turn.appraisal.robot_emotion
    ('fear', 'fear')
"""

from __future__ import annotations

from contextcue.agent.appraisal import (
    DEFAULT_STANDARDS,
    OCC_TO_PLUTCHIK,
    AppraisalFrame,
    AppraisalResult,
    GoalEffect,
    OCCEmotion,
    Standard,
    StandardJudgement,
    appraise,
)
from contextcue.agent.config import AgentConfig
from contextcue.agent.llm import (
    FallbackLLM,
    GeminiClient,
    LLMClient,
    LLMOutputError,
    LLMUnavailableError,
    OpenAICompatibleClient,
    ScriptedLLM,
    llm_from_env,
)
from contextcue.agent.pipeline import Agent, AgentTurn, ChatTurn
from contextcue.agent.steps import SMALL_TALK, Extraction, Narration, Selection

__all__ = [
    "DEFAULT_STANDARDS",
    "OCC_TO_PLUTCHIK",
    "SMALL_TALK",
    "Agent",
    "AgentConfig",
    "AgentTurn",
    "AppraisalFrame",
    "AppraisalResult",
    "ChatTurn",
    "Extraction",
    "FallbackLLM",
    "GeminiClient",
    "GoalEffect",
    "LLMClient",
    "LLMOutputError",
    "LLMUnavailableError",
    "Narration",
    "OCCEmotion",
    "OpenAICompatibleClient",
    "ScriptedLLM",
    "Selection",
    "Standard",
    "StandardJudgement",
    "appraise",
    "llm_from_env",
]
