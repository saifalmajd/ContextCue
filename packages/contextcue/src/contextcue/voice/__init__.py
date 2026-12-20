"""Voice for ContextCue: speech in, the same turn as typed chat, speech out.

An adapter like the server, the MCP wrapper and the interface: the core never
imports it. Speech providers sit behind two small protocols,
:class:`SpeechToText` and :class:`TextToSpeech`, so they can be replaced. The
ones shipped here are local and free; the *simulated* ones are labelled as such
and exist so the demo and the tests run anywhere, without a microphone.

    >>> from contextcue.voice import AudioClip, SimulatedSTT, SimulatedTTS, voice_turn
    >>> from contextcue.voice.stt import samples, sample_path
    >>> clip = AudioClip.from_file(sample_path(samples()[0]))
    >>> result = voice_turn(clip, SimulatedSTT(), SimulatedTTS(), respond=my_chat_turn)  # doctest: +SKIP
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from contextcue.voice.audio import AudioClip, is_silent
from contextcue.voice.stt import SimulatedSTT, SpeechError, SpeechToText, Transcript, WhisperSTT
from contextcue.voice.tts import (
    EspeakTTS,
    GeminiTTS,
    KokoroTTS,
    SayTTS,
    SimulatedTTS,
    TextToSpeech,
    kokoro_ready,
)
from contextcue.voice.turn import Limits, VoiceResult, VoiceStatus, message, voice_turn

STT_CHOICES = ("auto", "whisper", "simulated", "off")
TTS_CHOICES = ("auto", "kokoro", "gemini", "say", "espeak", "simulated", "off")


@dataclass
class Voice:
    """The speech providers in use. ``tts`` is None when speech output is off."""

    stt: SpeechToText
    tts: TextToSpeech | None
    limits: Limits

    @property
    def simulated(self) -> bool:
        return self.stt.simulated or bool(self.tts and self.tts.simulated)

    def describe(self) -> str:
        return f"{self.stt.name} → {self.tts.name if self.tts else 'no speech output'}"


def _whisper_installed() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def make_stt(choice: str = "auto") -> SpeechToText | None:
    """``auto``: local Whisper when installed, otherwise the simulated recogniser."""
    if choice == "off":
        return None
    if choice == "whisper" or (choice == "auto" and _whisper_installed()):
        return WhisperSTT()
    if choice in ("simulated", "auto"):
        return SimulatedSTT()
    raise ValueError(f"unknown speech-to-text provider {choice!r}; use one of {STT_CHOICES}")


def _kokoro_usable() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    return kokoro_ready()


def make_tts(choice: str = "auto") -> TextToSpeech | None:
    """``auto``: Kokoro when installed and downloaded, else macOS ``say``, else ``espeak-ng``, else a chime.

    ``gemini`` is never picked by ``auto``: it sends the reply text to Google.
    """
    if choice == "off":
        return None
    if choice == "kokoro" or (choice == "auto" and _kokoro_usable()):
        return KokoroTTS()
    if choice == "gemini":
        return GeminiTTS()
    if choice == "say" or (choice == "auto" and shutil.which("say")):
        return SayTTS()
    if choice == "espeak" or (choice == "auto" and (shutil.which("espeak-ng") or shutil.which("espeak"))):
        return EspeakTTS()
    if choice in ("simulated", "auto"):
        return SimulatedTTS()
    raise ValueError(f"unknown text-to-speech provider {choice!r}; use one of {TTS_CHOICES}")


def make_voice(stt: str = "auto", tts: str = "auto", limits: Limits | None = None) -> Voice | None:
    """The providers for ``stt`` and ``tts``; None when speech input is off."""
    recogniser = make_stt(stt)
    if recogniser is None:
        return None
    return Voice(recogniser, make_tts(tts), limits or Limits())


__all__ = [
    "STT_CHOICES",
    "TTS_CHOICES",
    "AudioClip",
    "EspeakTTS",
    "GeminiTTS",
    "KokoroTTS",
    "Limits",
    "SayTTS",
    "SimulatedSTT",
    "SimulatedTTS",
    "SpeechError",
    "SpeechToText",
    "TextToSpeech",
    "Transcript",
    "Voice",
    "VoiceResult",
    "VoiceStatus",
    "WhisperSTT",
    "is_silent",
    "make_stt",
    "make_tts",
    "make_voice",
    "message",
    "voice_turn",
]
