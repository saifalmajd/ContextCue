"""OCC appraisal: from appraisal variables to the robot's emotion.

The core engine maps each event type to one fixed robot emotion (``ELICITS``).
This module does the appraisal the OCC model describes (Ortony, Clore and
Collins, *The Cognitive Structure of Emotions*, 1988) for the situation at hand:

- **consequences of events**, judged against the robot's goals: joy and distress
  when the consequence is current, hope and fear when it is a prospect, and
  happy-for and pity for consequences that fall on the user;
- **actions of agents**, judged against the robot's standards: pride and shame
  when the robot acted, admiration and reproach when the user did;
- **compounds** of the two: gratification, remorse, gratitude and anger.

The appraisal itself is deterministic: the same :class:`AppraisalFrame` always
gives the same emotions. Only the frame may come from an LLM, which reads the
situation; the rules below turn it into emotions, and every step is recorded.

Each OCC emotion is mapped to one of Plutchik's 32 emotions, the emotion set of
the knowledge graph, at the intensity the appraisal gives. The mapping is a
modelling choice and is listed in :data:`OCC_TO_PLUTCHIK`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Degree = Literal["slight", "moderate", "strong"]
Likelihood = Literal["low", "medium", "high"]
Level = Literal["low", "medium", "high"]

OCCType = Literal[
    "joy",
    "distress",
    "hope",
    "fear",
    "happy_for",
    "pity",
    "pride",
    "shame",
    "admiration",
    "reproach",
    "gratification",
    "remorse",
    "gratitude",
    "anger",
]

#: Weight of the degree of an effect or of a judgement.
DEGREE_WEIGHT: dict[str, float] = {"slight": 1.0, "moderate": 2.0, "strong": 3.0}
#: Weight of a goal's priority: a strong effect on a low-priority goal moves the robot less.
PRIORITY_WEIGHT: dict[str, float] = {"low": 0.6, "medium": 0.8, "high": 1.0}
#: Weight of the likelihood of a prospect (OCC: hope and fear grow with likelihood).
LIKELIHOOD_WEIGHT: dict[str, float] = {"low": 0.5, "medium": 0.75, "high": 1.0}
#: Score thresholds: below ``medium`` is low, from ``high`` up is high.
THRESHOLDS: dict[str, float] = {"medium": 2.0, "high": 3.0}

#: OCC emotion -> Plutchik emotion at low, medium and high intensity.
OCC_TO_PLUTCHIK: dict[str, tuple[str, str, str]] = {
    "joy": ("serenity", "joy", "ecstasy"),
    "distress": ("pensiveness", "sadness", "grief"),
    "hope": ("interest", "optimism", "optimism"),
    "fear": ("apprehension", "fear", "terror"),
    "happy_for": ("serenity", "joy", "joy"),
    "pity": ("pensiveness", "sadness", "sadness"),
    "pride": ("serenity", "joy", "joy"),
    "shame": ("pensiveness", "remorse", "remorse"),
    "admiration": ("acceptance", "trust", "admiration"),
    "reproach": ("disapproval", "disapproval", "disapproval"),
    "gratification": ("serenity", "joy", "ecstasy"),
    "remorse": ("remorse", "remorse", "remorse"),
    "gratitude": ("acceptance", "love", "love"),
    "anger": ("annoyance", "anger", "anger"),
}

#: Order used to break ties between equally intense emotions: compounds first,
#: since they contain their parts, then attribution, prospects, well-being and
#: fortunes of the user.
TIE_ORDER: tuple[str, ...] = (
    "gratitude",
    "anger",
    "gratification",
    "remorse",
    "admiration",
    "reproach",
    "pride",
    "shame",
    "fear",
    "hope",
    "distress",
    "joy",
    "pity",
    "happy_for",
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Standard(_Model):
    """A norm the robot judges actions by (OCC "standards").

    ``applies_to`` says whose actions the norm is about: the user's, the robot's
    or anyone's. A judgement on someone else's action is ignored.
    """

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    description: str
    applies_to: Literal["user", "robot", "any"] = "any"


class GoalEffect(_Model):
    """How the event bears on one of the robot's goals."""

    goal: str = Field(description="Id of one of the robot's goals.")
    effect: Literal["promotes", "hinders"]
    degree: Degree = "moderate"


class StandardJudgement(_Model):
    """Whether the agent's action upholds or violates one of the robot's standards."""

    standard: str = Field(description="Id of one of the robot's standards.")
    verdict: Literal["upholds", "violates"]
    degree: Degree = "moderate"


class AppraisalFrame(_Model):
    """The appraisal variables of one situation, as OCC defines them."""

    goal_effects: list[GoalEffect] = Field(
        default_factory=list, description="Effects of the event on the robot's goals (desirability)."
    )
    prospect: Literal["current", "future"] = Field(
        default="current", description="'current' if the consequence has happened, 'future' if it is expected."
    )
    likelihood: Likelihood = Field(default="high", description="How likely a future consequence is.")
    user_fortune: Literal["good", "bad", "neutral"] = Field(
        default="neutral", description="Whether the event is good or bad for the user (fortunes of others)."
    )
    user_fortune_degree: Degree = "moderate"
    agent: Literal["user", "robot", "environment"] = Field(default="environment", description="Who caused the event.")
    standards: list[StandardJudgement] = Field(
        default_factory=list, description="Judgements of the agent's action against the robot's standards."
    )


class OCCEmotion(_Model):
    """One emotion the appraisal produced."""

    type: OCCType
    score: float
    intensity: Level
    plutchik: str
    because: str


class AppraisalResult(_Model):
    """The emotions the frame elicits, the dominant one and the robot emotion it gives."""

    frame: AppraisalFrame
    emotions: list[OCCEmotion]
    dominant: OCCEmotion | None
    robot_emotion: str | None = Field(description="Plutchik id of the dominant emotion; None if nothing was elicited.")
    notes: list[str] = Field(default_factory=list, description="Inputs that were ignored, and why.")


def level(score: float) -> Level:
    """Bucket an intensity score into low, medium or high."""
    if score >= THRESHOLDS["high"]:
        return "high"
    if score >= THRESHOLDS["medium"]:
        return "medium"
    return "low"


def _emotion(kind: OCCType, score: float, because: str) -> OCCEmotion:
    lvl = level(score)
    idx = {"low": 0, "medium": 1, "high": 2}[lvl]
    return OCCEmotion(
        type=kind, score=round(score, 3), intensity=lvl, plutchik=OCC_TO_PLUTCHIK[kind][idx], because=because
    )


def appraise(
    frame: AppraisalFrame,
    goals: Mapping[str, str],
    standards: Sequence[Standard],
) -> AppraisalResult:
    """Run the OCC rules on ``frame``.

    ``goals`` maps the robot's goal ids to their priority; ``standards`` are the
    norms the robot judges actions by. Goal effects and judgements that name an
    unknown goal or standard are ignored and listed in ``notes``.
    """
    notes: list[str] = []
    known_standards = {s.id: s for s in standards}

    # ---- consequences of events for the robot's goals (desirability)
    best: dict[str, tuple[float, str]] = {}
    for eff in frame.goal_effects:
        if eff.goal not in goals:
            notes.append(f"ignored goal effect on unknown goal {eff.goal!r}")
            continue
        prio = goals[eff.goal]
        score = DEGREE_WEIGHT[eff.degree] * PRIORITY_WEIGHT.get(prio, 0.8)
        valence = "desirable" if eff.effect == "promotes" else "undesirable"
        why = f"the event {eff.effect} {eff.goal} ({prio} priority) {eff.degree}ly"
        if score > best.get(valence, (0.0, ""))[0]:
            best[valence] = (score, why)

    emotions: list[OCCEmotion] = []
    if frame.prospect == "current":
        if "desirable" in best:
            emotions.append(_emotion("joy", *best["desirable"]))
        if "undesirable" in best:
            emotions.append(_emotion("distress", *best["undesirable"]))
    else:
        weight = LIKELIHOOD_WEIGHT[frame.likelihood]
        prospects: tuple[tuple[str, OCCType], ...] = (("desirable", "hope"), ("undesirable", "fear"))
        for valence, kind in prospects:
            if valence in best:
                score, why = best[valence]
                emotions.append(
                    _emotion(kind, score * weight, f"{why}, as a prospect of {frame.likelihood} likelihood")
                )

    # ---- consequences for the user (fortunes of others; the robot cares about the user)
    if frame.user_fortune != "neutral":
        fortune: OCCType = "happy_for" if frame.user_fortune == "good" else "pity"
        emotions.append(
            _emotion(
                fortune,
                DEGREE_WEIGHT[frame.user_fortune_degree],
                f"the event is {frame.user_fortune_degree}ly {frame.user_fortune} for the user",
            )
        )

    # ---- actions of agents, judged against standards (praiseworthiness)
    praise: tuple[float, str] | None = None
    blame: tuple[float, str] | None = None
    for j in frame.standards:
        if j.standard not in known_standards:
            notes.append(f"ignored judgement on unknown standard {j.standard!r}")
            continue
        if frame.agent == "environment":
            notes.append(f"ignored judgement on {j.standard!r}: nobody acted, so there is no agent to judge")
            continue
        target = known_standards[j.standard].applies_to
        if target not in ("any", frame.agent):
            notes.append(
                f"ignored judgement on {j.standard!r}: it is about the {target}'s actions, not the {frame.agent}'s"
            )
            continue
        score = DEGREE_WEIGHT[j.degree]
        why = f"the {frame.agent}'s action {j.verdict} the standard {j.standard} ({j.degree})"
        if j.verdict == "upholds" and (praise is None or score > praise[0]):
            praise = (score, why)
        if j.verdict == "violates" and (blame is None or score > blame[0]):
            blame = (score, why)

    if frame.agent == "robot":
        if praise:
            emotions.append(_emotion("pride", *praise))
        if blame:
            emotions.append(_emotion("shame", *blame))
    elif frame.agent == "user":
        if praise:
            emotions.append(_emotion("admiration", *praise))
        if blame:
            emotions.append(_emotion("reproach", *blame))

    # ---- compounds: an action and its consequence felt together (current consequences only)
    by_type: dict[str, OCCEmotion] = {e.type: e for e in emotions}
    compounds: tuple[tuple[OCCType, str, str], ...] = (
        ("gratitude", "admiration", "joy"),
        ("anger", "reproach", "distress"),
        ("gratification", "pride", "joy"),
        ("remorse", "shame", "distress"),
    )
    for compound, attribution, wellbeing in compounds:
        a, w = by_type.get(attribution), by_type.get(wellbeing)
        if a and w:
            emotions.append(_emotion(compound, max(a.score, w.score), f"{a.type} and {w.type} together"))

    emotions.sort(key=lambda e: (-e.score, TIE_ORDER.index(e.type)))
    dominant = emotions[0] if emotions else None
    return AppraisalResult(
        frame=frame,
        emotions=emotions,
        dominant=dominant,
        robot_emotion=dominant.plutchik if dominant else None,
        notes=notes,
    )


#: Standards an assistive robot for an older adult holds by default.
DEFAULT_STANDARDS: tuple[Standard, ...] = (
    Standard(
        id="respect_user_autonomy",
        description="The user's own choices are legitimate, including saying no to the robot.",
        applies_to="user",
    ),
    Standard(
        id="user_cares_for_health",
        description="The user looks after their health: medication, hydration, rest and movement.",
        applies_to="user",
    ),
    Standard(
        id="ask_for_help_when_needed",
        description="Asking for help when something is hard is a sensible thing to do.",
        applies_to="user",
    ),
    Standard(
        id="robot_keeps_commitments",
        description="The robot does what it said it would do, such as reminders, on time.",
        applies_to="robot",
    ),
    Standard(
        id="robot_respects_user",
        description="The robot never pressures, scolds or embarrasses the user.",
        applies_to="robot",
    ),
)
