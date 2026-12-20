"""One voice turn: audio in, the same text turn as typed chat, audio out.

::

    clip ─► checks (no audio, silence, too long) ─► transcribe ─► respond(text) ─► synthesize ─► reply audio

``respond`` is whatever the typed chat calls (in the interface,
:func:`contextcue.ui.session.chat_turn`), so voice adds no second decision path.
Each stage has a time limit and checks a cancel flag. A failure never reaches the
engine with a guess: the turn stops, says why, and the robot speaks a short,
neutral message instead of a decision.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, TypeVar

from contextcue.voice.audio import AudioClip, is_silent
from contextcue.voice.stt import SpeechError, SpeechToText, Transcript
from contextcue.voice.tts import TextToSpeech

T = TypeVar("T")


class VoiceStatus(StrEnum):
    OK = "ok"
    NO_AUDIO = "no_audio"  # nothing recorded: no microphone, permission refused, empty upload
    SILENCE = "silence"  # audio, but nobody spoke
    TOO_LONG = "too_long"
    UNRECOGNISED = "unrecognised"  # simulated recogniser: not one of the test clips
    STT_FAILED = "stt_failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    LLM_UNAVAILABLE = "llm_unavailable"  # every configured LLM provider is down or out of quota
    OUT_OF_SCRIPT = "out_of_script"  # the offline demo's scripted LLM does not know the sentence
    ERROR = "error"


#: What the robot says (and the page shows) when a turn stops early. No decision is made.
MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        VoiceStatus.NO_AUDIO: "I didn't receive any audio. Check the microphone, or type instead.",
        VoiceStatus.SILENCE: "I didn't hear anything. Please speak again, or type instead.",
        VoiceStatus.TOO_LONG: "That was too long for me. Please say it in a shorter sentence.",
        VoiceStatus.UNRECOGNISED: "The simulated recogniser only knows the test clips. Use local Whisper, or type.",
        VoiceStatus.STT_FAILED: "I couldn't make out the words. Could you say it again, or type it?",
        VoiceStatus.TIMEOUT: "That took too long, so I stopped. Please try again.",
        VoiceStatus.CANCELLED: "Stopped.",
        VoiceStatus.LLM_UNAVAILABLE: "Sorry, I can't think clearly right now. Please try again in a moment.",
        VoiceStatus.OUT_OF_SCRIPT: "In this offline demo I only know a few situations. Try one of the test "
        "sentences, or start me with a language model.",
        VoiceStatus.ERROR: "Something went wrong, so I stopped. Please try again.",
    },
    "it": {
        VoiceStatus.NO_AUDIO: "Non ho ricevuto audio. Controlli il microfono, oppure scriva.",
        VoiceStatus.SILENCE: "Non ho sentito nulla. Parli di nuovo, oppure scriva.",
        VoiceStatus.TOO_LONG: "Era troppo lungo per me. Me lo dica con una frase più breve.",
        VoiceStatus.UNRECOGNISED: "Il riconoscimento simulato conosce solo le registrazioni di prova. "
        "Usi Whisper in locale, oppure scriva.",
        VoiceStatus.STT_FAILED: "Non ho capito le parole. Può ripetere, o scriverlo?",
        VoiceStatus.TIMEOUT: "Ci ho messo troppo, quindi mi sono fermato. Riprovi, per favore.",
        VoiceStatus.CANCELLED: "Fermato.",
        VoiceStatus.LLM_UNAVAILABLE: "Mi scusi, in questo momento non riesco a ragionare. Riprovi tra poco.",
        VoiceStatus.OUT_OF_SCRIPT: "In questa demo offline conosco solo poche situazioni. Provi una delle frasi "
        "di prova, oppure mi avvii con un modello linguistico.",
        VoiceStatus.ERROR: "Qualcosa non ha funzionato, quindi mi sono fermato. Riprovi, per favore.",
    },
}


def message(status: VoiceStatus, language: str) -> str:
    return MESSAGES.get(language, MESSAGES["en"])[status]


class Cancelled(Exception):
    pass


class StageTimeout(Exception):
    def __init__(self, stage: str, seconds: float) -> None:
        super().__init__(f"{stage} took longer than {seconds:.0f} s")
        self.stage = stage


@dataclass
class Limits:
    """Time limits per stage, in seconds, and the longest clip accepted."""

    transcribe: float = 30.0
    respond: float = 120.0  # three LLM calls, with retries
    synthesize: float = 20.0
    max_clip: float = 30.0


@dataclass
class VoiceResult:
    status: VoiceStatus
    language: str
    transcript: Transcript | None = None
    turn: Any = None  # AgentTurn when status is OK
    reply_text: str = ""
    reply_audio: AudioClip | None = None
    detail: str = ""
    timings: dict[str, float] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == VoiceStatus.OK


def _staged(fn: Callable[[], T], stage: str, seconds: float, cancel: threading.Event | None) -> T:
    """Run ``fn`` in a worker thread; give up after ``seconds`` or as soon as ``cancel`` is set.

    A thread cannot be killed: on timeout or cancel its result is dropped and the
    turn moves on. The worker is a daemon, so it never keeps the process alive.
    """
    if cancel is not None and cancel.is_set():
        raise Cancelled
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"voice-{stage}")
    try:
        future = pool.submit(fn)
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise StageTimeout(stage, seconds)
            try:
                return future.result(timeout=min(0.1, remaining))
            except FutureTimeout:
                if cancel is not None and cancel.is_set():
                    raise Cancelled from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def voice_turn(
    clip: AudioClip | None,
    stt: SpeechToText,
    tts: TextToSpeech | None,
    respond: Callable[[str], Any],
    *,
    language: str = "en",
    detect_language: bool = True,
    limits: Limits | None = None,
    cancel: threading.Event | None = None,
    is_unavailable: Callable[[BaseException], bool] = lambda err: False,
) -> VoiceResult:
    """Listen, run the same turn as typed chat, speak.

    ``language`` ("en" or "it") is the language of the messages. With
    ``detect_language`` the recogniser detects what the user spoke, so an Italian
    speaker is understood on an English page; without it, ``language`` is forced.
    The reply is spoken in the language the user spoke. ``respond(text)`` must return an object with a
    ``reply`` attribute (an ``AgentTurn``). ``is_unavailable`` tells provider
    outages apart from other errors.
    """
    lim = limits or Limits()
    timings: dict[str, float] = {}

    def stop(status: VoiceStatus, lang: str, detail: str = "", transcript: Transcript | None = None) -> VoiceResult:
        text = message(status, lang)
        audio = None
        if tts is not None and status not in (VoiceStatus.CANCELLED, VoiceStatus.TIMEOUT):
            try:
                audio = _staged(lambda: tts.synthesize(text, lang), "synthesize", lim.synthesize, None)
            except Exception:  # the message is on screen anyway
                audio = None
        return VoiceResult(status, lang, transcript, None, text, audio, detail, timings)

    if clip is None or len(clip.samples) == 0:
        return stop(VoiceStatus.NO_AUDIO, language)
    if clip.duration > lim.max_clip:
        return stop(VoiceStatus.TOO_LONG, language, f"{clip.duration:.1f} s > {lim.max_clip:.0f} s")
    if is_silent(clip):
        return stop(VoiceStatus.SILENCE, language)

    try:
        t0 = time.monotonic()
        hint = None if detect_language else language
        transcript = _staged(lambda: stt.transcribe(clip, hint), "transcribe", lim.transcribe, cancel)
        timings["transcribe"] = time.monotonic() - t0
    except Cancelled:
        return stop(VoiceStatus.CANCELLED, language)
    except StageTimeout as err:
        return stop(VoiceStatus.TIMEOUT, language, str(err))
    except SpeechError as err:
        status = VoiceStatus.UNRECOGNISED if err.kind == "unrecognised" else VoiceStatus.STT_FAILED
        return stop(status, language, str(err))
    except Exception as err:
        return stop(VoiceStatus.STT_FAILED, language, f"{type(err).__name__}: {err}")

    spoken = transcript.language if transcript.language in MESSAGES else language
    if not transcript.text.strip():
        return stop(VoiceStatus.SILENCE, spoken, transcript=transcript)

    try:
        t0 = time.monotonic()
        turn = _staged(lambda: respond(transcript.text), "respond", lim.respond, cancel)
        timings["respond"] = time.monotonic() - t0
    except Cancelled:
        return stop(VoiceStatus.CANCELLED, spoken, transcript=transcript)
    except StageTimeout as err:
        return stop(VoiceStatus.TIMEOUT, spoken, str(err), transcript)
    except Exception as err:
        status = VoiceStatus.LLM_UNAVAILABLE if is_unavailable(err) else VoiceStatus.ERROR
        return stop(status, spoken, f"{type(err).__name__}: {err}", transcript)

    reply = str(getattr(turn, "reply", "") or "")
    audio = None
    detail = ""
    if tts is not None and reply:
        try:
            t0 = time.monotonic()
            audio = _staged(lambda: tts.synthesize(reply, spoken), "synthesize", lim.synthesize, cancel)
            timings["synthesize"] = time.monotonic() - t0
        except Cancelled:
            # The decision stands (it is in the trace); only the speech was stopped.
            detail = "speech cancelled"
        except Exception as err:  # the reply is still shown as text
            detail = f"speech failed: {err}"
    return VoiceResult(VoiceStatus.OK, spoken, transcript, turn, reply, audio, detail, timings)
