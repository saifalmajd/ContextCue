"""Text to speech: a small protocol and its providers.

- :class:`KokoroTTS`: Kokoro, an open neural voice that runs on this computer
  (``[kokoro]`` extra, one-time model download). Natural in English, good in Italian.
- :class:`GeminiTTS`: Google's hosted voices. Natural in both languages, but the
  reply text leaves the machine and it needs a key, so it is never chosen by ``auto``.
- :class:`SayTTS` uses the macOS ``say`` command (voices Samantha and Alice).
- :class:`EspeakTTS` uses ``espeak-ng`` on Linux.
- :class:`SimulatedTTS` makes a short, soft chime instead of a voice, for machines
  with none of these. The interface labels it, and the reply is always shown as text.

Apart from Gemini, all of them are local and free. Nothing is written to disk,
except ``say`` and ``espeak``'s file in a private temporary directory, deleted
as soon as it is read back.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request
from pathlib import Path
from typing import Any, ClassVar, Protocol, runtime_checkable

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


# --------------------------------------------------------------------------- Kokoro (local, neural)

KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
#: The model files and their sizes in bytes (Apache-2.0 model weights).
KOKORO_FILES = {"kokoro-v1.0.onnx": 325_532_387, "voices-v1.0.bin": 28_214_398}


def kokoro_dir() -> Path:
    """Where Kokoro's model lives: ``CONTEXTCUE_KOKORO_DIR``, else the user's cache folder."""
    if env := os.environ.get("CONTEXTCUE_KOKORO_DIR"):
        return Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "contextcue" / "kokoro"


def kokoro_ready(folder: Path | None = None) -> bool:
    folder = folder or kokoro_dir()
    return all((folder / name).is_file() for name in KOKORO_FILES)


def download_kokoro(folder: Path | None = None, *, quiet: bool = False) -> Path:  # pragma: no cover - network
    """Download Kokoro's model files once (about 350 MB). Each file is written whole or not at all."""
    folder = folder or kokoro_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for name, size in KOKORO_FILES.items():
        target = folder / name
        if target.is_file() and target.stat().st_size == size:
            continue
        if not quiet:
            print(f"downloading {name} ({size / 1e6:.0f} MB) to {folder}")
        part = target.with_suffix(target.suffix + ".part")
        urllib.request.urlretrieve(f"{KOKORO_RELEASE}/{name}", part)
        if part.stat().st_size != size:
            part.unlink()
            raise SpeechError("tts_failed", f"{name} downloaded incompletely; run the download again")
        part.replace(target)
    return folder


class KokoroTTS:
    """Kokoro, an open neural voice, on this computer. Needs the ``[kokoro]`` extra and the model files.

    Voices from ``CONTEXTCUE_KOKORO_VOICE_EN`` / ``_IT`` (default ``af_heart``, ``if_sara``).
    """

    simulated = False
    languages: ClassVar[dict[str, str]] = {"en": "en-us", "it": "it"}

    def __init__(
        self,
        folder: Path | None = None,
        voices: dict[str, str] | None = None,
        speed: float = 1.0,
        model: Any = None,
    ) -> None:
        self.folder = folder or kokoro_dir()
        self.voices = voices or {
            "en": os.environ.get("CONTEXTCUE_KOKORO_VOICE_EN", "af_heart"),
            "it": os.environ.get("CONTEXTCUE_KOKORO_VOICE_IT", "if_sara"),
        }
        self.speed = speed
        self.name = "Kokoro (local)"
        self._model = model  # a loaded model, or one with the same create(); for tests
        self._lock = threading.Lock()
        if model is None:
            try:
                import kokoro_onnx  # noqa: F401
            except ImportError as err:
                raise SpeechError(
                    "tts_failed", "Kokoro needs the [kokoro] extra: pip install 'contextcue[kokoro]'"
                ) from err
            if not kokoro_ready(self.folder):
                raise SpeechError(
                    "tts_failed", "Kokoro's model is not downloaded: run 'contextcue-call --download-voice'"
                )

    def load(self) -> None:
        """Load the model and warm it up now (a few seconds), rather than on the first reply."""
        with self._lock:
            if self._model is None:  # pragma: no cover - needs the model files
                from kokoro_onnx import Kokoro

                self._model = Kokoro(str(self.folder / "kokoro-v1.0.onnx"), str(self.folder / "voices-v1.0.bin"))
                for lang, word in (("en", "Hi."), ("it", "Ciao.")):  # the first call per language is slow
                    self._model.create(word, voice=self.voices[lang], lang=self.languages[lang])

    def synthesize(self, text: str, language: str) -> AudioClip:
        self.load()
        lang = language if language in self.languages else "en"
        try:
            with self._lock:  # one ONNX session, used by one thread at a time
                audio, rate = self._model.create(
                    text, voice=self.voices[lang], speed=self.speed, lang=self.languages[lang]
                )
        except Exception as err:
            raise SpeechError("tts_failed", f"Kokoro: {err}") from err
        return AudioClip(np.asarray(audio, dtype=np.float32), int(rate))


# --------------------------------------------------------------------------- Gemini (hosted)

#: How the hosted voice is asked to speak, per language.
_GEMINI_STYLE = {
    "en": "Say this warmly and naturally, like a kind native English speaker talking to an older friend:",
    "it": "Di' questo con calore e naturalezza, come un'italiana madrelingua che parla a una persona anziana:",
}


class GeminiTTS:
    """Google's hosted voices. Natural, but the reply text is sent to Google and it needs ``GEMINI_API_KEY``.

    Model from ``CONTEXTCUE_GEMINI_TTS_MODEL``, voice from ``CONTEXTCUE_GEMINI_TTS_VOICE``.
    Never chosen by ``auto``: only when asked for by name.
    """

    simulated = False
    rate = 24_000  # Gemini returns 16-bit mono PCM at 24 kHz

    def __init__(self, client: Any = None, model: str | None = None, voice: str | None = None) -> None:
        self.model = model or os.environ.get("CONTEXTCUE_GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
        self.voice = voice or os.environ.get("CONTEXTCUE_GEMINI_TTS_VOICE", "Aoede")
        self.name = f"Gemini {self.voice} (hosted)"
        if client is None:
            key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not key:
                raise SpeechError("tts_failed", "Gemini's voice needs GEMINI_API_KEY in the environment")
            try:
                from google import genai
            except ImportError as err:
                raise SpeechError("tts_failed", "Gemini's voice needs the [llm] extra") from err
            client = genai.Client(api_key=key)
        self._client = client

    def synthesize(self, text: str, language: str) -> AudioClip:
        style = _GEMINI_STYLE.get(language, _GEMINI_STYLE["en"])
        try:
            from google.genai import types

            config: Any = types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.voice)
                    )
                ),
            )
        except ImportError:  # a test client without the SDK
            config = {"response_modalities": ["AUDIO"], "voice": self.voice}
        try:
            response = self._client.models.generate_content(model=self.model, contents=f"{style} {text}", config=config)
            data = response.candidates[0].content.parts[0].inline_data.data
        except Exception as err:
            raise SpeechError("tts_failed", f"Gemini: {type(err).__name__}: {str(err)[:160]}") from err
        pcm = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        if pcm.size == 0:
            raise SpeechError("tts_failed", "Gemini returned no audio")
        return AudioClip(pcm, self.rate)
