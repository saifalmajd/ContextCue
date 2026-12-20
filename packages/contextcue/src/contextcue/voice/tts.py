"""Text to speech: a small protocol and three providers.

- :class:`SayTTS` uses the macOS ``say`` command (voices Samantha and Alice).
- :class:`EspeakTTS` uses ``espeak-ng`` on Linux.
- :class:`SimulatedTTS` makes a short, soft chime instead of a voice, for machines
  with neither. The interface labels it, and the reply is always shown as text.

All of them are local and free. The synthesised file lives in a private
temporary directory only while it is read back, then it is deleted.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from contextcue.voice.audio import AudioClip
from contextcue.voice.stt import SpeechError


@runtime_checkable
class TextToSpeech(Protocol):
    name: str
    simulated: bool

    def synthesize(self, text: str, language: str) -> AudioClip:
        """``text`` spoken in ``language`` ("en" or "it")."""
        ...


def _run(cmd: list[str], out: Path, timeout: float) -> AudioClip:
    try:
        proc = subprocess.run(cmd, capture_output=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired as err:
        raise SpeechError("timeout", f"{cmd[0]} took longer than {timeout:.0f} s") from err
    except OSError as err:
        raise SpeechError("tts_failed", str(err)) from err
    if proc.returncode != 0 or not out.exists():
        raise SpeechError("tts_failed", proc.stderr.decode(errors="replace")[:200])
    return AudioClip.from_file(out)


class SayTTS:
    """macOS ``say``. Voices from ``CONTEXTCUE_TTS_VOICE_EN`` / ``_IT`` (default Samantha, Alice)."""

    simulated = False

    def __init__(self, voices: dict[str, str] | None = None, timeout: float = 20.0) -> None:
        exe = shutil.which("say")
        if exe is None:
            raise SpeechError("tts_failed", "the 'say' command is not available (macOS only)")
        self._exe = exe
        self.voices = voices or {
            "en": os.environ.get("CONTEXTCUE_TTS_VOICE_EN", "Samantha"),
            "it": os.environ.get("CONTEXTCUE_TTS_VOICE_IT", "Alice"),
        }
        self.timeout = timeout
        self.name = "macOS say (local)"

    def synthesize(self, text: str, language: str) -> AudioClip:
        voice = self.voices.get(language, self.voices["en"])
        with tempfile.TemporaryDirectory(prefix="contextcue-tts-") as tmp:
            out = Path(tmp) / "reply.wav"
            cmd = [self._exe, "-v", voice, "--file-format=WAVE", "--data-format=LEI16@22050", "-o", str(out), text]
            return _run(cmd, out, self.timeout)


class EspeakTTS:
    """``espeak-ng`` (Linux). Robotic but local and free."""

    simulated = False

    def __init__(self, timeout: float = 20.0) -> None:
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if exe is None:
            raise SpeechError("tts_failed", "espeak-ng is not installed")
        self._exe = exe
        self.timeout = timeout
        self.name = f"{Path(exe).name} (local)"

    def synthesize(self, text: str, language: str) -> AudioClip:  # pragma: no cover - not on macOS CI
        with tempfile.TemporaryDirectory(prefix="contextcue-tts-") as tmp:
            out = Path(tmp) / "reply.wav"
            voice = language if language in ("en", "it") else "en"
            return _run([self._exe, "-v", voice, "-w", str(out), text], out, self.timeout)


class SimulatedTTS:
    """A soft two-note chime, longer for longer replies. Not a voice: the reply is read on screen."""

    name = "simulated (chime, no voice)"
    simulated = True

    def __init__(self, rate: int = 16_000) -> None:
        self.rate = rate

    def synthesize(self, text: str, language: str) -> AudioClip:
        seconds = min(0.3 + 0.05 * len(text.split()), 1.5)
        t = np.arange(int(self.rate * seconds)) / self.rate
        half = len(t) // 2
        freq = np.where(np.arange(len(t)) < half, 660.0, 880.0)
        fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.05)
        return AudioClip((0.15 * np.sin(2 * np.pi * freq * t) * fade).astype(np.float32), self.rate)
