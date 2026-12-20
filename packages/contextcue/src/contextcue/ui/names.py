"""Readable names for the ids the page shows, in English and Italian.

The graph stores ids and English names. The page shows a readable name in the
interface language and keeps the id as the value, so nothing sent to the agent
changes with the language. Ids not listed here (for example a standard added in
the profile) fall back to the graph's name or to the id itself.
"""

from __future__ import annotations

import re

from contextcue.models import RuleFiring

_IT: dict[str, dict[str, str]] = {
    "event": {
        "user_requests_help": "L'utente chiede aiuto",
        "user_expresses_sadness": "L'utente esprime tristezza",
        "user_expresses_loneliness": "L'utente esprime solitudine",
        "user_declines_activity": "L'utente rifiuta un'attività",
        "user_accepts_activity": "L'utente accetta un'attività",
        "user_expresses_boredom": "L'utente esprime noia",
        "user_missed_medication": "L'utente ha saltato un farmaco",
        "user_inactive_for_long": "L'utente è inattivo da tanto",
        "family_visit_cancelled": "Una visita dei familiari è saltata",
        "robot_failed_commitment": "Il robot non ha mantenuto un impegno",
    },
    "strategy": {
        "offer_help": "Offrire aiuto diretto",
        "guide_step_by_step": "Guidare passo passo",
        "reassure": "Rassicurare",
        "keep_company": "Fare compagnia",
        "encourage_small_step": "Incoraggiare un piccolo passo",
        "praise_effort": "Lodare l'impegno",
        "acknowledge_choice": "Accettare la scelta",
        "apologize_and_repair": "Scusarsi e rimediare",
        "offer_alternative_activity": "Proporre una scelta aperta",
        "suggest_gardening": "Proporre il giardinaggio",
        "suggest_music": "Proporre la musica",
        "suggest_reading": "Proporre la lettura",
        "suggest_walk": "Proporre una breve passeggiata",
        "suggest_video_call_family": "Proporre una videochiamata",
        "suggest_memory_game": "Proporre un gioco di memoria",
        "remind_medication": "Ricordare il farmaco",
        "remind_hydration": "Ricordare di bere",
        "check_in": "Chiedere come sta",
        "suggest_rest": "Proporre di riposare",
        "offer_comforting_gesture": "Gesto di conforto",
        "insist_on_activity": "Insistere sull'attività",
        "change_subject": "Cambiare discorso",
    },
    "goal": {
        "goal_well_being": "Benessere",
        "goal_autonomy": "Autonomia",
        "goal_social_engagement": "Vita sociale",
    },
    "state": {
        "available": "Disponibile",
        "low_battery": "Batteria scarica",
        "critical_battery": "Batteria critica",
        "charging": "In carica",
        "limited_mobility": "Movimento limitato",
        "display_unavailable": "Schermo non disponibile",
    },
    "activity": {
        "gardening": "Giardinaggio",
        "music": "Musica",
        "reading": "Lettura",
        "walk": "Passeggiata",
        "video_call_family": "Videochiamata",
        "medication": "Farmaci",
        "hydration": "Bere",
        "memory_game": "Gioco di memoria",
        "rest": "Riposo",
    },
    "interest": {
        "interest_gardening": "Giardinaggio",
        "interest_music": "Ascoltare musica",
        "interest_reading": "Leggere il giornale",
        "interest_family": "Restare in contatto con la famiglia",
        "interest_walking": "Brevi passeggiate",
        "interest_memory_games": "Giochi di memoria",
        "interest_choir": "Cantare nel coro",
    },
    "standard": {
        "respect_user_autonomy": "Rispettare l'autonomia dell'utente",
        "user_cares_for_health": "L'utente si prende cura della salute",
        "ask_for_help_when_needed": "Chiedere aiuto quando serve",
        "robot_keeps_commitments": "Il robot mantiene gli impegni",
        "robot_respects_user": "Il robot rispetta l'utente",
    },
    "emotion": {
        "joy": "gioia",
        "trust": "fiducia",
        "fear": "paura",
        "surprise": "sorpresa",
        "sadness": "tristezza",
        "disgust": "disgusto",
        "anger": "rabbia",
        "anticipation": "anticipazione",
        "serenity": "serenità",
        "ecstasy": "estasi",
        "acceptance": "accettazione",
        "admiration": "ammirazione",
        "apprehension": "apprensione",
        "terror": "terrore",
        "distraction": "distrazione",
        "amazement": "stupore",
        "pensiveness": "malinconia",
        "grief": "dolore",
        "boredom": "noia",
        "loathing": "repulsione",
        "annoyance": "fastidio",
        "rage": "furia",
        "interest": "interesse",
        "vigilance": "vigilanza",
        "love": "amore",
        "submission": "sottomissione",
        "awe": "soggezione",
        "disapproval": "disapprovazione",
        "remorse": "rimorso",
        "contempt": "disprezzo",
        "aggressiveness": "aggressività",
        "optimism": "ottimismo",
    },
    "occ": {
        "joy": "gioia",
        "distress": "afflizione",
        "hope": "speranza",
        "fear": "paura",
        "happy_for": "felicità per l'utente",
        "pity": "dispiacere per l'utente",
        "pride": "orgoglio",
        "shame": "vergogna",
        "admiration": "ammirazione",
        "reproach": "biasimo",
        "gratification": "gratificazione",
        "remorse": "rimorso",
        "gratitude": "gratitudine",
        "anger": "rabbia",
    },
    "role": {"assistive_companion": "robot di compagnia e assistenza"},
    "personality": {"warm": "affettuoso"},
    "standard_desc": {
        "respect_user_autonomy": "Le scelte dell'utente sono legittime, anche quando dice di no al robot.",
        "user_cares_for_health": "L'utente si prende cura della salute: farmaci, idratazione, riposo e movimento.",
        "ask_for_help_when_needed": "Chiedere aiuto quando qualcosa è difficile è una scelta sensata.",
        "robot_keeps_commitments": "Il robot fa quello che ha detto, per esempio i promemoria, in orario.",
        "robot_respects_user": "Il robot non mette mai pressione, non rimprovera e non mette in imbarazzo l'utente.",
    },
    "value": {
        "none": "nessuno",
        "promotes": "favorisce",
        "hinders": "ostacola",
        "slight": "lieve",
        "moderate": "medio",
        "strong": "forte",
        "low": "bassa",
        "medium": "media",
        "high": "alta",
        "current": "già avvenuta",
        "future": "attesa",
        "neutral": "neutro",
        "good": "positivo",
        "bad": "negativo",
        "environment": "nessuno (ambiente)",
        "user": "l'utente",
        "robot": "il robot",
        "accepted": "accettata",
        "declined": "rifiutata",
        "ignored": "ignorata",
        "positive": "positivo",
        "negative": "negativo",
        "feasible": "fattibile",
        "caution": "con avviso",
        "excluded": "esclusa",
        "emotion": "emozioni",
        "interest": "interessi",
        "experience": "esperienze",
        "user_emotion": "emozione dell'utente",
        "robot_emotion": "emozione del robot",
        "llm": "LLM",
        "engine": "motore",
    },
}

_EN_VALUE = {
    "none": "none",
    "environment": "nobody (environment)",
    "current": "already happened",
    "future": "expected",
    "happy_for": "happy for the user",
    "pity": "sorry for the user",
    "user_emotion": "user emotion",
    "robot_emotion": "robot emotion",
    "emotion": "emotions",
    "interest": "interests",
    "experience": "experiences",
}

_EN: dict[str, dict[str, str]] = {
    "goal": {"goal_well_being": "Well-being", "goal_autonomy": "Autonomy", "goal_social_engagement": "Social life"},
    "standard": {
        "respect_user_autonomy": "Respect the user's autonomy",
        "user_cares_for_health": "The user cares for their health",
        "ask_for_help_when_needed": "Ask for help when needed",
        "robot_keeps_commitments": "The robot keeps its commitments",
        "robot_respects_user": "The robot respects the user",
    },
    "activity": {"video_call_family": "Video call", "memory_game": "Memory game", "hydration": "Drinking"},
    "occ": {"happy_for": "happy for the user", "pity": "sorry for the user"},
    "role": {"assistive_companion": "assistive companion"},
    "value": _EN_VALUE,
}


def name(kind: str, ident: str | None, lang: str, fallback: str | None = None) -> str:
    """Readable name of ``ident`` (an id of ``kind``) in ``lang``."""
    if ident is None:
        return "-"
    table = _IT if lang == "it" else _EN
    found = table.get(kind, {}).get(ident)
    if found:
        return found
    if fallback is not None:
        return fallback
    return ident.replace("_", " ")


def choices(kind: str, ids: list[str], lang: str, names: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """(label, value) pairs for a Gradio Radio, CheckboxGroup or Dropdown."""
    return [(name(kind, i, lang, (names or {}).get(i)), i) for i in ids]


_GOAL = re.compile(
    r"the event (promotes|hinders) (\w+) \((\w+) priority\) (\w+)ly(?:, as a prospect of (\w+) likelihood)?"
)
_FORTUNE = re.compile(r"the event is (\w+)ly (good|bad) for the user")
_STANDARD = re.compile(r"the (user|robot)'s action (upholds|violates) the standard (\w+) \((\w+)\)")
_TOGETHER = re.compile(r"(\w+) and (\w+) together")


def because(text: str, lang: str) -> str:
    """The appraisal's ``because`` text, made readable and translated."""
    it = lang == "it"
    m = _GOAL.fullmatch(text)
    if m:
        eff, goal, prio, deg, lik = m.groups()
        g = name("goal", goal, lang)
        if it:
            v, p, d = name("value", eff, lang), name("value", prio, lang), name("value", deg, lang)
            out = f"l'evento {v} {g} (priorità {p}), in modo {d}"
            return out + (f", come prospettiva con probabilità {name('value', lik, lang)}" if lik else "")
        out = f"the event {eff} {g} ({prio} priority), {deg}"
        return out + (f", as a prospect of {lik} likelihood" if lik else "")
    m = _FORTUNE.fullmatch(text)
    if m:
        deg, val = m.groups()
        if it:
            return f"l'evento è {name('value', val, lang)} per l'utente, in modo {name('value', deg, lang)}"
        return f"the event is {deg}ly {val} for the user"
    m = _STANDARD.fullmatch(text)
    if m:
        agent, verdict, std, deg = m.groups()
        s = name("standard", std, lang)
        if it:
            who = "dell'utente" if agent == "user" else "del robot"
            v = "rispetta" if verdict == "upholds" else "viola"
            return f"l'azione {who} {v} lo standard «{s}» ({name('value', deg, lang)})"
        return f"the {agent}'s action {verdict} the standard “{s}” ({deg})"
    m = _TOGETHER.fullmatch(text)
    if m:
        a, w = m.groups()
        joiner = " e " if it else " and "
        return name("occ", a, lang) + joiner + name("occ", w, lang) + (" insieme" if it else " together")
    return text


def reason(f: RuleFiring, lang: str) -> str:
    """A feasibility rule that fired, as a short sentence."""
    it = lang == "it"
    if f.rule == "maladaptive":
        return "strategia dannosa, mai scelta" if it else "harmful strategy, never chosen"
    if f.rule == "missing_capability":
        missing = f.detail.split(":", 1)[-1].strip()
        return f"il robot non ha: {missing}" if it else f"the robot lacks: {missing}"
    if f.rule == "state_limit":
        state = name("state", f.source.id if f.source else None, lang)
        lvl = {"complete": "blocco totale", "partial": "limite parziale", "significant": "limite forte"}.get(
            f.level or "", f.level or ""
        )
        return f"stato «{state}» ({lvl})" if it else f"state “{state}” ({f.level})"
    if f.rule == "right_to_decline":
        return "l'utente l'ha rifiutata, non si insiste" if it else "the user declined it; no insisting"
    if f.rule == "user_preference":
        return "preferenza dell'utente" if it else "user preference"
    return f.detail
