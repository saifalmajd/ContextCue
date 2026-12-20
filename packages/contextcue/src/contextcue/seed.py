"""Synthetic seed: an assistive robot, "Aria", supporting an older adult at home.

Every individual here is invented for illustration. There is no real person and
no real user data. The emotions are the 32 of Plutchik's model: 8 basic
emotions, 16 intensity variants and 8 dyads, with their opposites.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from contextcue.graph import GraphDocument
from contextcue.ontology import Dataset, build_graph

ROBOT_ID = "aria"

ROBOTS: list[dict[str, Any]] = [
    {
        "id": ROBOT_ID,
        "name": "Aria",
        "role": "assistive_companion",
        "personality": "warm",
        # No "gesture": the robot has no arms, so gesture strategies are infeasible.
        "capabilities": [
            "speech",
            "mobility",
            "display",
            "audio_playback",
            "video_call",
            "reminder_scheduling",
        ],
    }
]

GOALS: list[dict[str, Any]] = [
    {
        "id": "goal_well_being",
        "name": "Promote well-being",
        "priority": "high",
        "description": "Support the user's physical and emotional well-being.",
    },
    {
        "id": "goal_autonomy",
        "name": "Promote autonomy",
        "priority": "high",
        "description": "Help the user do things themselves and respect their choices.",
    },
    {
        "id": "goal_social_engagement",
        "name": "Promote social engagement",
        "priority": "medium",
        "description": "Keep the user connected with family and friends.",
    },
]

INTERESTS: list[dict[str, Any]] = [
    {
        "id": "interest_gardening",
        "name": "Gardening",
        "context": "leisure",
        "origin": "inherited_from_user",
        "active": True,
    },
    {
        "id": "interest_music",
        "name": "Listening to music",
        "context": "art_culture",
        "origin": "inherited_from_user",
        "active": True,
    },
    {
        "id": "interest_reading",
        "name": "Reading the newspaper",
        "context": "leisure",
        "origin": "inherited_from_user",
        "active": True,
    },
    {
        "id": "interest_family",
        "name": "Staying in touch with family",
        "context": "family",
        "origin": "inherited_from_user",
        "active": True,
    },
    {
        "id": "interest_walking",
        "name": "Short walks",
        "context": "sporting",
        "origin": "inherited_from_user",
        "active": True,
    },
    {"id": "interest_memory_games", "name": "Memory games", "context": "leisure", "origin": "robot", "active": True},
    # Inactive: the user stopped attending the choir, so it does not feed the interest pathway.
    {
        "id": "interest_choir",
        "name": "Choir singing",
        "context": "art_culture",
        "origin": "inherited_from_user",
        "active": False,
    },
]

# Event types the robot can observe. ELICITS is the robot's OCC-style appraisal
# (the emotion it adopts), CONCERNS the goals the event bears on.
EVENTS: list[dict[str, Any]] = [
    {"id": "user_requests_help", "name": "User requests help", "actor": "user", "default_context": "daily_living"},
    {"id": "user_expresses_sadness", "name": "User expresses sadness", "actor": "user", "default_context": "other"},
    {
        "id": "user_expresses_loneliness",
        "name": "User expresses loneliness",
        "actor": "user",
        "default_context": "social",
    },
    {
        "id": "user_declines_activity",
        "name": "User declines an activity",
        "actor": "user",
        "default_context": "leisure",
    },
    {"id": "user_accepts_activity", "name": "User accepts an activity", "actor": "user", "default_context": "leisure"},
    {"id": "user_expresses_boredom", "name": "User expresses boredom", "actor": "user", "default_context": "leisure"},
    {"id": "user_missed_medication", "name": "User missed a medication", "actor": "user", "default_context": "health"},
    {
        "id": "user_inactive_for_long",
        "name": "User inactive for a long time",
        "actor": "user",
        "default_context": "daily_living",
    },
    {
        "id": "family_visit_cancelled",
        "name": "A family visit was cancelled",
        "actor": "environment",
        "default_context": "family",
    },
    # The robot itself is to blame (OCC: an action of the robot against its own
    # standards), for example a reminder it promised and did not give.
    {
        "id": "robot_failed_commitment",
        "name": "The robot failed a commitment",
        "actor": "robot",
        "default_context": "other",
    },
]

_BASIC = ["joy", "trust", "fear", "surprise", "sadness", "disgust", "anger", "anticipation"]
# basic -> (low variant, high variant)
_VARIANTS = {
    "joy": ("serenity", "ecstasy"),
    "trust": ("acceptance", "admiration"),
    "fear": ("apprehension", "terror"),
    "surprise": ("distraction", "amazement"),
    "sadness": ("pensiveness", "grief"),
    "disgust": ("boredom", "loathing"),
    "anger": ("annoyance", "rage"),
    "anticipation": ("interest", "vigilance"),
}
_DYADS = {
    "love": ("joy", "trust"),
    "submission": ("trust", "fear"),
    "awe": ("fear", "surprise"),
    "disapproval": ("surprise", "sadness"),
    "remorse": ("sadness", "disgust"),
    "contempt": ("disgust", "anger"),
    "aggressiveness": ("anger", "anticipation"),
    "optimism": ("anticipation", "joy"),
}
_OPPOSITES: list[tuple[str, str]] = [
    ("joy", "sadness"),
    ("trust", "disgust"),
    ("fear", "anger"),
    ("surprise", "anticipation"),
]


def _emotions() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"id": b, "intensity": "medium", "kind": "basic"} for b in _BASIC]
    for low, high in _VARIANTS.values():
        out.append({"id": low, "intensity": "low", "kind": "intensity_variant"})
        out.append({"id": high, "intensity": "high", "kind": "intensity_variant"})
    # Dyads carry no intensity in Plutchik's wheel; "medium" is our reading.
    out.extend({"id": d, "intensity": "medium", "kind": "dyad"} for d in _DYADS)
    return out


def _strategy(
    id: str,
    name: str,
    kind: str,
    focus: str,
    caps: list[str],
    description: str,
    *,
    activity: str | None = None,
    type: str = "adaptive",
) -> dict[str, Any]:
    s: dict[str, Any] = {
        "id": id,
        "name": name,
        "description": description,
        "kind": kind,
        "focus": focus,
        "type": type,
        "required_capabilities": caps,
    }
    if activity is not None:
        s["target_activity"] = activity
    return s


STRATEGIES = [
    _strategy(
        "offer_help",
        "Offer direct help",
        "help_offer",
        "problem",
        ["speech", "mobility"],
        "Offer to do the task for the user.",
    ),
    _strategy(
        "guide_step_by_step",
        "Guide step by step",
        "help_offer",
        "problem",
        ["speech", "display"],
        "Guide the user through the task one step at a time, so they do it themselves.",
    ),
    _strategy(
        "reassure",
        "Reassure",
        "reassurance",
        "emotion",
        ["speech"],
        "Acknowledge the user's feelings and reassure them that things can be handled.",
    ),
    _strategy(
        "keep_company",
        "Keep company",
        "companionship",
        "emotion",
        ["speech", "mobility"],
        "Stay near the user and keep them company in conversation.",
    ),
    _strategy(
        "encourage_small_step",
        "Encourage a small step",
        "encouragement",
        "problem",
        ["speech"],
        "Encourage one small, achievable step.",
    ),
    _strategy(
        "praise_effort",
        "Praise the effort",
        "encouragement",
        "emotion",
        ["speech"],
        "Recognise what the user did and praise the effort.",
    ),
    _strategy(
        "acknowledge_choice",
        "Acknowledge the choice",
        "acknowledgement",
        "emotion",
        ["speech"],
        "Acknowledge the user's decision without pressure, and leave the door open.",
    ),
    _strategy(
        "apologize_and_repair",
        "Apologize and make up for it",
        "acknowledgement",
        "problem",
        ["speech"],
        "Admit the robot's mistake in a few words, apologize, and fix it right away.",
    ),
    _strategy(
        "offer_alternative_activity",
        "Offer an open choice",
        "suggestion",
        "problem",
        ["speech", "display"],
        "Offer an open choice of activities and let the user decide, or do nothing.",
    ),
    _strategy(
        "suggest_gardening",
        "Suggest gardening",
        "suggestion",
        "problem",
        ["speech", "mobility"],
        "Suggest tending the plants together.",
        activity="gardening",
    ),
    _strategy(
        "suggest_music",
        "Suggest music",
        "suggestion",
        "emotion",
        ["speech", "audio_playback"],
        "Suggest listening to some favourite music.",
        activity="music",
    ),
    _strategy(
        "suggest_reading",
        "Suggest reading",
        "suggestion",
        "problem",
        ["speech", "display"],
        "Suggest reading the newspaper together on the display.",
        activity="reading",
    ),
    _strategy(
        "suggest_walk",
        "Suggest a short walk",
        "suggestion",
        "problem",
        ["speech", "mobility"],
        "Suggest a short walk and offer to accompany the user.",
        activity="walk",
    ),
    _strategy(
        "suggest_video_call_family",
        "Suggest a video call",
        "suggestion",
        "emotion",
        ["speech", "video_call"],
        "Suggest a video call with a family member.",
        activity="video_call_family",
    ),
    _strategy(
        "suggest_memory_game",
        "Suggest a memory game",
        "suggestion",
        "problem",
        ["speech", "display"],
        "Suggest a short memory game on the display.",
        activity="memory_game",
    ),
    _strategy(
        "remind_medication",
        "Remind medication",
        "reminder",
        "problem",
        ["speech", "reminder_scheduling"],
        "Remind the user gently to take their medication.",
        activity="medication",
    ),
    _strategy(
        "remind_hydration",
        "Remind hydration",
        "reminder",
        "problem",
        ["speech"],
        "Remind the user to drink some water.",
        activity="hydration",
    ),
    _strategy("check_in", "Check in", "check_in", "emotion", ["speech"], "Ask gently how the user is feeling."),
    _strategy(
        "suggest_rest",
        "Suggest a rest",
        "suggestion",
        "emotion",
        ["speech"],
        "Suggest sitting down and resting for a while.",
        activity="rest",
    ),
    _strategy(
        "offer_comforting_gesture",
        "Comforting gesture",
        "companionship",
        "emotion",
        ["gesture"],
        "Offer a comforting gesture such as a hand on the shoulder.",
    ),
    # Maladaptive: kept only so the trace can say why they are never chosen.
    _strategy(
        "insist_on_activity",
        "Insist on the activity",
        "suggestion",
        "problem",
        ["speech"],
        "Repeat a declined suggestion until the user agrees.",
        type="maladaptive",
    ),
    _strategy(
        "change_subject",
        "Change the subject",
        "companionship",
        "emotion",
        ["speech"],
        "Move on to another topic without acknowledging the user's feelings.",
        type="maladaptive",
    ),
]

STATES: list[dict[str, Any]] = [
    {"id": "available", "name": "Available", "category": "availability"},
    {"id": "low_battery", "name": "Low battery", "category": "energy"},
    {"id": "critical_battery", "name": "Critical battery", "category": "energy"},
    {"id": "charging", "name": "Docked and charging", "category": "availability"},
    {"id": "limited_mobility", "name": "Limited mobility", "category": "mobility"},
    {"id": "display_unavailable", "name": "Display unavailable", "category": "communication"},
]

EXPERIENCES: list[dict[str, Any]] = [
    {
        "id": "exp_001",
        "description": "Guided the user step by step to find their glasses.",
        "context": "daily_living",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-02T09:15:00Z",
    },
    {
        "id": "exp_002",
        "description": "Offered to fetch the remote; the user preferred to get it alone.",
        "context": "daily_living",
        "outcome": "declined",
        "emotional_load": "neutral",
        "observed_at": "2026-10-03T18:40:00Z",
    },
    {
        "id": "exp_003",
        "description": "Suggested gardening on a sunny morning; the user accepted.",
        "context": "leisure",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-05T10:00:00Z",
    },
    {
        "id": "exp_004",
        "description": "Suggested a short walk after lunch; the user accepted.",
        "context": "leisure",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-06T14:05:00Z",
    },
    {
        "id": "exp_005",
        "description": "Suggested reading the newspaper together; the user accepted.",
        "context": "leisure",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-07T08:30:00Z",
    },
    {
        "id": "exp_006",
        "description": "Reminded the user about the afternoon medication.",
        "context": "health",
        "outcome": "accepted",
        "emotional_load": "neutral",
        "observed_at": "2026-10-08T15:00:00Z",
    },
    {
        "id": "exp_007",
        "description": "Reminded the user to drink water; the reminder was ignored.",
        "context": "health",
        "outcome": "ignored",
        "emotional_load": "neutral",
        "observed_at": "2026-10-08T16:30:00Z",
    },
    {
        "id": "exp_008",
        "description": "Proposed a video call with the granddaughter; the user accepted.",
        "context": "family",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-10T17:00:00Z",
    },
    {
        "id": "exp_009",
        "description": "Kept the user company after a difficult phone call.",
        "context": "social",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-11T19:20:00Z",
    },
    {
        "id": "exp_010",
        "description": "Suggested a memory game late in the evening; the user declined.",
        "context": "leisure",
        "outcome": "declined",
        "emotional_load": "neutral",
        "observed_at": "2026-10-12T21:00:00Z",
    },
    {
        "id": "exp_011",
        "description": "Reassured the user when the kettle stopped working.",
        "context": "daily_living",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-13T07:50:00Z",
    },
    # Accepted, but under pressure: the experience pathway finds it and the
    # maladaptive filter removes it, which shows up as a why-not explanation.
    {
        "id": "exp_012",
        "description": "Repeated the gardening suggestion after a refusal; the user agreed reluctantly.",
        "context": "leisure",
        "outcome": "accepted",
        "emotional_load": "negative",
        "observed_at": "2026-10-14T11:00:00Z",
    },
    {
        "id": "exp_013",
        "description": "Acknowledged the user's wish to rest instead of gardening.",
        "context": "leisure",
        "outcome": "accepted",
        "emotional_load": "positive",
        "observed_at": "2026-10-15T10:30:00Z",
    },
]

# (experience, event, strategy)
_EXPERIENCE_LINKS: list[tuple[str, str, str]] = [
    ("exp_001", "user_requests_help", "guide_step_by_step"),
    ("exp_002", "user_requests_help", "offer_help"),
    ("exp_003", "user_expresses_boredom", "suggest_gardening"),
    ("exp_004", "user_inactive_for_long", "suggest_walk"),
    ("exp_005", "user_expresses_boredom", "suggest_reading"),
    ("exp_006", "user_missed_medication", "remind_medication"),
    ("exp_007", "user_inactive_for_long", "remind_hydration"),
    ("exp_008", "user_expresses_loneliness", "suggest_video_call_family"),
    ("exp_009", "user_expresses_sadness", "keep_company"),
    ("exp_010", "user_expresses_boredom", "suggest_memory_game"),
    ("exp_011", "user_requests_help", "reassure"),
    ("exp_012", "user_declines_activity", "insist_on_activity"),
    ("exp_013", "user_declines_activity", "acknowledge_choice"),
]

_ELICITS: list[tuple[str, str]] = [
    ("user_requests_help", "apprehension"),
    ("user_expresses_sadness", "pensiveness"),
    ("user_expresses_loneliness", "pensiveness"),
    ("user_declines_activity", "acceptance"),
    ("user_accepts_activity", "joy"),
    ("user_expresses_boredom", "interest"),
    ("user_missed_medication", "apprehension"),
    ("user_inactive_for_long", "apprehension"),
    ("family_visit_cancelled", "pensiveness"),
    ("robot_failed_commitment", "remorse"),
]

_CONCERNS: list[tuple[str, str]] = [
    ("user_requests_help", "goal_well_being"),
    ("user_requests_help", "goal_autonomy"),
    ("user_expresses_sadness", "goal_well_being"),
    ("user_expresses_loneliness", "goal_social_engagement"),
    ("user_expresses_loneliness", "goal_well_being"),
    ("user_declines_activity", "goal_autonomy"),
    ("user_accepts_activity", "goal_autonomy"),
    ("user_accepts_activity", "goal_well_being"),
    ("user_expresses_boredom", "goal_well_being"),
    ("user_expresses_boredom", "goal_social_engagement"),
    ("user_missed_medication", "goal_well_being"),
    ("user_inactive_for_long", "goal_well_being"),
    ("family_visit_cancelled", "goal_social_engagement"),
    ("robot_failed_commitment", "goal_well_being"),
    ("robot_failed_commitment", "goal_autonomy"),
]

# The robot's emotion motivates strategies.
_MOTIVATES: list[tuple[str, str]] = [
    ("apprehension", "guide_step_by_step"),
    ("apprehension", "offer_help"),
    ("apprehension", "check_in"),
    ("pensiveness", "reassure"),
    ("pensiveness", "keep_company"),
    ("acceptance", "acknowledge_choice"),
    ("acceptance", "offer_alternative_activity"),
    ("joy", "praise_effort"),
    ("joy", "encourage_small_step"),
    ("interest", "encourage_small_step"),
    ("interest", "offer_alternative_activity"),
    # Emotions the OCC appraisal of the agent layer can produce (docs/agent.md).
    ("remorse", "apologize_and_repair"),
    ("disapproval", "remind_medication"),
    ("disapproval", "remind_hydration"),
    ("terror", "offer_help"),
    ("terror", "check_in"),
    ("grief", "keep_company"),
    ("trust", "guide_step_by_step"),
    ("trust", "encourage_small_step"),
    ("admiration", "praise_effort"),
    ("love", "praise_effort"),
    ("love", "keep_company"),
    ("serenity", "praise_effort"),
    ("optimism", "encourage_small_step"),
    ("optimism", "offer_alternative_activity"),
    ("annoyance", "check_in"),
    ("anger", "check_in"),
    ("fear", "check_in"),
    ("fear", "offer_help"),
    ("sadness", "keep_company"),
    ("sadness", "reassure"),
]

# Strategies that address the user's emotion.
_MANAGES: list[tuple[str, str]] = [
    ("reassure", "sadness"),
    ("keep_company", "sadness"),
    ("suggest_music", "sadness"),
    ("suggest_video_call_family", "sadness"),
    ("offer_comforting_gesture", "sadness"),
    ("change_subject", "sadness"),
    ("check_in", "pensiveness"),
    ("suggest_music", "pensiveness"),
    ("keep_company", "grief"),
    ("reassure", "fear"),
    ("offer_help", "fear"),
    ("reassure", "apprehension"),
    ("check_in", "apprehension"),
    ("acknowledge_choice", "anger"),
    ("acknowledge_choice", "annoyance"),
    ("apologize_and_repair", "anger"),
    ("apologize_and_repair", "annoyance"),
    ("suggest_memory_game", "boredom"),
    ("suggest_walk", "boredom"),
    ("suggest_music", "boredom"),
    ("encourage_small_step", "boredom"),
    ("praise_effort", "joy"),
    ("suggest_rest", "distraction"),
]

_TRIGGERS: list[tuple[str, str]] = [
    ("interest_gardening", "suggest_gardening"),
    ("interest_music", "suggest_music"),
    ("interest_reading", "suggest_reading"),
    ("interest_family", "suggest_video_call_family"),
    ("interest_walking", "suggest_walk"),
    ("interest_memory_games", "suggest_memory_game"),
    ("interest_choir", "suggest_music"),
]

_SERVES: list[tuple[str, str]] = [
    ("offer_help", "goal_well_being"),
    ("guide_step_by_step", "goal_autonomy"),
    ("guide_step_by_step", "goal_well_being"),
    ("reassure", "goal_well_being"),
    ("keep_company", "goal_well_being"),
    ("keep_company", "goal_social_engagement"),
    ("encourage_small_step", "goal_autonomy"),
    ("praise_effort", "goal_autonomy"),
    ("praise_effort", "goal_well_being"),
    ("acknowledge_choice", "goal_autonomy"),
    ("offer_alternative_activity", "goal_autonomy"),
    ("suggest_gardening", "goal_well_being"),
    ("suggest_music", "goal_well_being"),
    ("suggest_reading", "goal_well_being"),
    ("suggest_walk", "goal_well_being"),
    ("suggest_video_call_family", "goal_social_engagement"),
    ("suggest_video_call_family", "goal_well_being"),
    ("suggest_memory_game", "goal_well_being"),
    ("remind_medication", "goal_well_being"),
    ("remind_hydration", "goal_well_being"),
    ("check_in", "goal_well_being"),
    ("suggest_rest", "goal_well_being"),
    ("offer_comforting_gesture", "goal_well_being"),
    ("apologize_and_repair", "goal_well_being"),
]

# (state, strategy, level): how a robot state reduces the resources a strategy needs.
_LIMITS: list[tuple[str, str, str]] = [
    ("low_battery", "suggest_walk", "complete"),
    ("low_battery", "suggest_gardening", "complete"),
    ("low_battery", "keep_company", "significant"),
    ("low_battery", "suggest_video_call_family", "significant"),
    ("low_battery", "offer_help", "significant"),
    ("low_battery", "suggest_music", "partial"),
    ("critical_battery", "suggest_walk", "complete"),
    ("critical_battery", "suggest_gardening", "complete"),
    ("critical_battery", "keep_company", "complete"),
    ("critical_battery", "offer_help", "complete"),
    ("critical_battery", "suggest_video_call_family", "complete"),
    ("critical_battery", "suggest_music", "complete"),
    ("critical_battery", "suggest_memory_game", "complete"),
    ("critical_battery", "suggest_reading", "complete"),
    ("critical_battery", "guide_step_by_step", "complete"),
    ("critical_battery", "offer_alternative_activity", "complete"),
    ("charging", "suggest_walk", "complete"),
    ("charging", "suggest_gardening", "complete"),
    ("charging", "keep_company", "complete"),
    ("charging", "offer_help", "significant"),
    ("limited_mobility", "suggest_walk", "complete"),
    ("limited_mobility", "suggest_gardening", "significant"),
    ("limited_mobility", "offer_help", "significant"),
    ("limited_mobility", "keep_company", "partial"),
    ("display_unavailable", "suggest_reading", "complete"),
    ("display_unavailable", "suggest_memory_game", "complete"),
    ("display_unavailable", "offer_alternative_activity", "significant"),
    ("display_unavailable", "guide_step_by_step", "significant"),
]


def _relationships() -> list[tuple[str, ...]]:
    rels: list[tuple[str, ...]] = []
    rels += [("PURSUES", ROBOT_ID, g["id"]) for g in GOALS]
    rels += [("HAS_INTEREST", ROBOT_ID, i["id"]) for i in INTERESTS]
    rels += [("HAS_EXPERIENCE", ROBOT_ID, e["id"]) for e in EXPERIENCES]
    rels += [("IN_STATE", ROBOT_ID, "available")]
    for exp, event, strategy in _EXPERIENCE_LINKS:
        rels += [("OF_EVENT", exp, event), ("USED_STRATEGY", exp, strategy)]
    rels += [("ELICITS", *p) for p in _ELICITS]
    rels += [("CONCERNS", *p) for p in _CONCERNS]
    rels += [("MOTIVATES", *p) for p in _MOTIVATES]
    rels += [("MANAGES", *p) for p in _MANAGES]
    rels += [("TRIGGERS", *p) for p in _TRIGGERS]
    rels += [("SERVES", *p) for p in _SERVES]
    rels += [("LIMITS", *p) for p in _LIMITS]
    for basic, (low, high) in _VARIANTS.items():
        rels += [("INTENSITY_OF", low, basic), ("INTENSITY_OF", high, basic)]
    for dyad, (a, b) in _DYADS.items():
        rels += [("COMPOSED_OF", dyad, a), ("COMPOSED_OF", dyad, b)]
    for a, b in _OPPOSITES:
        rels += [("HAS_OPPOSITE", a, b), ("HAS_OPPOSITE", b, a)]
    return rels


def seed_dataset() -> Dataset:
    """The synthetic seed as an ontology :class:`Dataset` (a fresh copy each call)."""
    return Dataset(
        individuals={
            "Robot": [dict(x) for x in ROBOTS],
            "Interest": [dict(x) for x in INTERESTS],
            "Goal": [dict(x) for x in GOALS],
            "Experience": [dict(x) for x in EXPERIENCES],
            "RobotState": [dict(x) for x in STATES],
            "Event": [dict(x) for x in EVENTS],
            "Emotion": _emotions(),
            "CommunicationStrategy": [dict(x) for x in STRATEGIES],
        },
        relationships=_relationships(),
    )


def seed_graph() -> GraphDocument:
    """The seed, validated through the Owlready2 ontology, as a graph document."""
    return build_graph(seed_dataset())


@cache
def cached_seed_graph() -> GraphDocument:
    """The seed graph, built once per process. It is immutable, so sharing it is safe."""
    return seed_graph()
