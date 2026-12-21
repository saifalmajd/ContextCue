"""Demo scenarios for the agent layer, and a scripted LLM that answers them offline.

With ``--live`` (and ``GEMINI_API_KEY`` set) the same sentences go to Gemini; by
default a scripted LLM plays the model, so the demo runs anywhere.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from contextcue.agent.llm import LLMOutputError, ScriptedLLM
from contextcue.agent.pipeline import AgentTurn
from contextcue.agent.steps import SMALL_TALK

SMALL_TALK_MARK = f'set event_type to "{SMALL_TALK}"'  # in the extract prompt when small talk is allowed


@dataclass(frozen=True)
class Scenario:
    title: str
    text: str
    robot_states: list[str] | None = None
    observations: list[str] = field(default_factory=list)
    # What the scripted LLM answers for each step.
    extraction: dict[str, Any] = field(default_factory=dict)
    choice: str | None = None
    rationale: str = ""
    reply: str = ""
    explanation: str = ""
    # Italian version, used when the robot replies in Italian
    text_it: str = ""
    reading_it: str = ""
    rationale_it: str = ""
    reply_it: str = ""
    explanation_it: str = ""


SCENARIOS: list[Scenario] = [
    Scenario(
        title="The user forgot the morning pill",
        text="Oh no, the pill this morning... I completely forgot about it.",
        extraction={
            "event_type": "user_missed_medication",
            "target_activity": "medication",
            "user_emotion": "apprehension",
            "declined_activities": [],
            "appraisal": {
                "goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
                "prospect": "future",
                "likelihood": "medium",
                "user_fortune": "bad",
                "user_fortune_degree": "moderate",
                "agent": "user",
                "standards": [{"standard": "user_cares_for_health", "verdict": "violates", "degree": "slight"}],
            },
            "reading": "The user skipped a dose and is worried; their health may suffer if it is not taken.",
        },
        choice="remind_medication",
        rationale="My fear is about the user's health in the next hours, so the most useful thing is a gentle "
        "reminder; the slight reproach must not turn into blame.",
        reply="Don't worry, it happens. Shall we take it now, with a glass of water?",
        explanation="I reminded you because missing a dose can affect your health, and looking after your "
        "well-being is my main goal. I kept it gentle: forgetting is normal.",
        text_it="Oh no, la pastiglia di stamattina... me ne sono completamente dimenticato.",
        reading_it="L'utente ha saltato una dose ed è preoccupato; la sua salute potrebbe risentirne.",
        rationale_it="La mia paura riguarda la salute dell'utente nelle prossime ore, quindi la cosa più utile è "
        "un promemoria gentile; il lieve biasimo non deve diventare un rimprovero.",
        reply_it="Non si preoccupi, capita. La prendiamo adesso, con un bicchiere d'acqua?",
        explanation_it="Gliel'ho ricordato perché saltare una dose può fare male alla salute, e il suo benessere è "
        "il mio obiettivo principale. L'ho fatto con gentilezza: dimenticare è normale.",
    ),
    Scenario(
        title="A family visit was cancelled",
        text="My daughter just called, she can't come on Sunday anymore.",
        extraction={
            "event_type": "family_visit_cancelled",
            "target_activity": None,
            "user_emotion": "sadness",
            "declined_activities": [],
            "appraisal": {
                "goal_effects": [{"goal": "goal_social_engagement", "effect": "hinders", "degree": "strong"}],
                "prospect": "current",
                "user_fortune": "bad",
                "user_fortune_degree": "strong",
                "agent": "environment",
                "standards": [],
            },
            "reading": "The user was looking forward to the visit and is sad that it was cancelled.",
        },
        choice="suggest_video_call_family",
        rationale="I feel sorry for the user and their social engagement is hindered; a video call keeps the "
        "contact with the daughter alive, and it was accepted in a similar situation before.",
        reply="I'm sorry, I know you were waiting for her. Would you like to call her on video, just to say hello?",
        explanation="I suggested a video call because the visit mattered to you and keeping in touch with your "
        "family is one of my goals. Last time a call helped in a similar moment.",
        text_it="Ha appena chiamato mia figlia, domenica non può più venire.",
        reading_it="L'utente aspettava la visita ed è triste perché è saltata.",
        rationale_it="Mi dispiace per l'utente e la sua vita sociale ne risente; una videochiamata mantiene vivo "
        "il contatto con la figlia, e in una situazione simile era stata accettata.",
        reply_it="Mi dispiace, so che la aspettava. Le va di chiamarla in video, anche solo per un saluto?",
        explanation_it="Le ho proposto una videochiamata perché la visita era importante per lei e restare in "
        "contatto con la famiglia è uno dei miei obiettivi. L'ultima volta una chiamata l'aveva aiutata.",
    ),
    Scenario(
        title="The user says no to gardening while the battery is low",
        text="No thanks, I don't feel like gardening today.",
        robot_states=["low_battery"],
        extraction={
            "event_type": "user_declines_activity",
            "target_activity": "gardening",
            "user_emotion": "annoyance",
            "declined_activities": ["gardening"],
            "appraisal": {
                "goal_effects": [],
                "prospect": "current",
                "user_fortune": "neutral",
                "agent": "user",
                "standards": [{"standard": "respect_user_autonomy", "verdict": "upholds", "degree": "moderate"}],
            },
            "reading": "The user does not want to garden today and is a little annoyed by the suggestion.",
        },
        choice="acknowledge_choice",
        rationale="Saying no is the user's right and I appraise it as legitimate; acknowledging it without "
        "pressure is the best fit.",
        reply="Of course, no problem. Just tell me if you feel like doing something later.",
        explanation="You said no, and that is your choice to make, so I did not insist. I also avoided "
        "suggesting a walk, because my battery is low.",
        text_it="No grazie, oggi il giardinaggio non mi va.",
        reading_it="L'utente oggi non vuole fare giardinaggio ed è un po' infastidito dalla proposta.",
        rationale_it="Dire di no è un diritto dell'utente e lo valuto come legittimo; prenderne atto senza "
        "insistere è la scelta migliore.",
        reply_it="Certo, nessun problema. Mi dica pure se più tardi le va di fare qualcosa.",
        explanation_it="Ha detto di no, ed è una sua scelta, quindi non ho insistito. Ho anche evitato di proporre "
        "una passeggiata, perché ho la batteria scarica.",
    ),
]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


_ITALIAN = {
    "ciao", "buongiorno", "buonasera", "buonanotte", "salve", "grazie", "come", "sta", "stai", "bene", "arrivederci",
    "sono", "che", "non", "mi", "va", "piacere", "tutto", "oggi", "lei", "anche", "molto", "allora", "dopo",
}  # fmt: skip

#: Canned small talk of the scripted demo LLM: (phrases, English reply, Italian reply). Not generated, and
#: labelled as scripted on the pages. A sentence is small talk only if it is short and contains one of the phrases.
SMALL_TALK_REPLIES: list[tuple[tuple[str, ...], str, str]] = [
    (
        ("thanks", "thank you", "grazie"),
        "You're welcome, any time.",
        "Si figuri, è un piacere.",
    ),
    (
        ("bye", "goodbye", "good night", "see you", "arrivederci", "buonanotte", "a dopo", "a più tardi"),
        "Bye for now. I'm right here whenever you need me.",
        "A più tardi, allora. Sono qui quando vuole.",
    ),
    (
        ("how are you", "how's it going", "come sta", "come stai", "come va"),
        "I'm well, thanks for asking. And you, how's your day going?",
        "Sto bene, grazie che me lo chiede. E Lei, come va la giornata?",
    ),
    (
        ("hello", "hi", "hey", "good morning", "good evening", "ciao", "buongiorno", "buonasera", "salve"),
        "Hello! It's lovely to hear from you. How are you feeling today?",
        "Buongiorno! Che piacere sentirLa. Come si sente oggi?",
    ),
]
SMALL_TALK_DEFAULT = ("I'm listening. Tell me more.", "La ascolto. Mi racconti pure.")
SMALL_TALK_MAX_WORDS = 8


class OutsideScriptError(KeyError, LLMOutputError):
    """The scripted demo LLM does not know this sentence: it is neither a demo situation nor small talk."""


def _small_talk(text: str) -> tuple[str, str] | None:
    words = _words(text)
    if not words or len(words) > SMALL_TALK_MAX_WORDS:
        return None
    padded = f" {' '.join(words)} "
    for phrases, en, it in SMALL_TALK_REPLIES:
        if any(f" {' '.join(_words(p))} " in padded for p in phrases):
            return en, it
    return None


def is_small_talk(text: str) -> bool:
    """Whether the scripted demo LLM treats ``text`` as small talk."""
    return _small_talk(text) is not None


def small_talk_reply(text: str) -> str:
    """The scripted reply to small talk, in English or Italian."""
    words = set(_words(text))
    italian = len(words & _ITALIAN) > 0 and not words & {"hello", "the", "you", "thanks", "how"}
    en, it = _small_talk(text) or SMALL_TALK_DEFAULT
    return it if italian else en


def _user_said(prompt: str) -> str:
    """What the user said, from a narrate or chat prompt (JSON); the whole prompt otherwise."""
    try:
        data = json.loads(prompt)
    except ValueError:
        return prompt
    return str(data.get("user_said") or "") if isinstance(data, dict) else prompt


def scripted_llm() -> ScriptedLLM:
    """A scripted LLM that answers the three demo scenarios."""

    def find(prompt: str) -> tuple[Scenario, bool]:
        """The scenario the prompt is about, and whether the user spoke Italian.

        Exact sentences match first. A transcript from speech recognition may differ
        in punctuation or a word, so a sentence also matches when nearly all of its
        words are in the prompt.
        """
        for scenario in SCENARIOS:
            keys = [scenario.text, scenario.text_it, scenario.extraction.get("reading", ""), scenario.reading_it]
            if any(k and k in prompt for k in keys):
                return scenario, scenario.text_it in prompt
        words = set(_words(prompt))
        best: tuple[float, Scenario | None, bool] = (0.0, None, False)
        for scenario in SCENARIOS:
            for sentence, italian in ((scenario.text, False), (scenario.text_it, True)):
                own = _words(sentence)
                score = sum(w in words for w in own) / len(own)
                if score > best[0]:
                    best = (score, scenario, italian)
        if best[1] is None or best[0] < 0.8:
            raise KeyError("the scripted LLM only knows the demo scenarios")
        return best[1], best[2]

    def handler(task: str, system: str, prompt: str) -> dict[str, Any]:
        if task == "chat":
            return {"reply": small_talk_reply(_user_said(prompt))}
        try:
            s, spoke_italian = find(_user_said(prompt) if task in ("narrate", "choose_and_say") else prompt)
        except KeyError:
            said = prompt.rsplit('"""', 2)[-2] if prompt.count('"""') >= 2 else prompt
            if task == "extract" and SMALL_TALK_MARK in system and is_small_talk(said):
                return {"event_type": SMALL_TALK, "appraisal": {}, "reading": "The user is making small talk."}
            raise OutsideScriptError(
                "the scripted demo LLM only knows the demo situations and a little small talk"
            ) from None
        italian = spoke_italian if task in ("narrate", "choose_and_say") else ("in Italian" in system)
        if task == "extract":
            return {**s.extraction, "reading": s.reading_it} if italian else s.extraction
        if task == "select":
            return {"strategy": s.choice, "rationale": s.rationale_it if italian else s.rationale}
        if task == "choose_and_say":
            if italian:
                return {
                    "strategy": s.choice,
                    "rationale": s.rationale_it,
                    "reply": s.reply_it,
                    "explanation": s.explanation_it,
                }
            return {"strategy": s.choice, "rationale": s.rationale, "reply": s.reply, "explanation": s.explanation}
        if italian:
            return {"reply": s.reply_it, "explanation": s.explanation_it}
        return {"reply": s.reply, "explanation": s.explanation}

    return ScriptedLLM(handler, name="scripted-demo")


def render(turn: AgentTurn, title: str) -> str:
    """A readable report of one turn."""
    out = [f"== {title}", f'  user said      : "{turn.text}"']
    if turn.extraction:
        out.append(f"  reading (LLM)  : {turn.extraction.reading}")
        out.append(f"  event          : {turn.context.event.type}   user emotion: {turn.context.user_emotion}")
    if turn.appraisal:
        out.append("  OCC appraisal  :")
        for e in turn.appraisal.emotions:
            out.append(f"    {e.type:<13} {e.intensity:<6} -> {e.plutchik:<12} because {e.because}")
        for n in turn.appraisal.notes:
            out.append(f"    note: {n}")
    elicits = turn.decision.trace.resolved.robot_emotion
    out.append(f"  robot emotion  : {elicits.id if elicits else None} (source: {turn.robot_emotion_source})")
    excluded = [c for c in turn.decision.alternatives if c.verdict == "excluded"]
    for c in excluded:
        out.append(f"  excluded       : {c.id:<26} {'; '.join(f.detail for f in c.exclusions)}")
    if turn.selection:
        out.append(f"  shortlist      : {', '.join(turn.selection.shortlist)} (engine rank order)")
        out.append(f"  chosen         : {turn.selection.strategy} (by {turn.selection.chosen_by})")
        out.append(f"  rationale      : {turn.selection.rationale}")
    out.append(f'  robot says     : "{turn.reply}"')
    out.append(f"  explanation    : {turn.explanation}")
    return "\n".join(out)
