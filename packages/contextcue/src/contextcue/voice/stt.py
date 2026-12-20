"""Speech to text: a small protocol and two providers.

- :class:`WhisperSTT` runs faster-whisper on this machine (``[voice]`` extra).
  No key and no paid service; the model is downloaded once, then works offline.
- :class:`SimulatedSTT` does no recognition at all. It identifies the bundled test
  clips (``contextcue/voice/samples``) by their sound and returns their known text,
  so the voice demo is reproducible anywhere. Every transcript it returns is
  marked ``simulated``, and the interface says so.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from importlib import resources
from typing import Any, Protocol, runtime_checkable

import numpy as np

from contextcue.voice.audio import STT_RATE, AudioClip


class SpeechError(RuntimeError):
    """A speech step could not finish. ``kind`` says why, for a clear message."""

    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.detail = detail


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str | None  # "en", "it" or None when unknown
    provider: str
    simulated: bool = False


@runtime_checkable
class SpeechToText(Protocol):
    name: str
    simulated: bool

    def transcribe(self, clip: AudioClip, language: str | None = None) -> Transcript:
        """The words in ``clip``. ``language`` is a hint ("en", "it"); None lets the provider detect it."""
        ...


# --------------------------------------------------------------------------- local Whisper


class WhisperSTT:
    """faster-whisper on the CPU (``pip install 'contextcue[voice]'``).

    ``model`` defaults to ``CONTEXTCUE_WHISPER_MODEL`` or ``base``. The model is
    loaded on first use; with ``HF_HUB_OFFLINE=1`` it must already be cached.
    """

    simulated = False
    #: Languages the interface supports; a detection outside them falls back to the likelier of these.
    languages = ("en", "it")

    def __init__(self, model: str | None = None, device: str = "cpu", compute_type: str = "int8") -> None:
        try:
            import faster_whisper  # noqa: F401
        except ImportError as err:
            raise ImportError("WhisperSTT needs the [voice] extra: pip install 'contextcue[voice]'") from err
        self.model_name = model or os.environ.get("CONTEXTCUE_WHISPER_MODEL", "base")
        self.name = f"whisper:{self.model_name} (local)"
        self._device = device
        self._compute_type = compute_type
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(self.model_name, device=self._device, compute_type=self._compute_type)
        return self._model

    def transcribe(self, clip: AudioClip, language: str | None = None) -> Transcript:  # pragma: no cover - model
        model = self._load()
        audio = clip.resample(STT_RATE).samples.astype(np.float32)
        segments, info = model.transcribe(audio, language=language, vad_filter=True, beam_size=5)
        detected = getattr(info, "language", language)
        if language is None and detected not in self.languages:
            # Short clips are sometimes taken for a neighbouring language: keep to the supported ones.
            probs = dict(getattr(info, "all_language_probs", None) or [])
            detected = max(self.languages, key=lambda code: probs.get(code, 0.0))
            segments, info = model.transcribe(audio, language=detected, vad_filter=True, beam_size=5)
        text = " ".join(s.text.strip() for s in segments).strip()
        return Transcript(text=text, language=detected, provider=self.name)


# --------------------------------------------------------------------------- simulated


@dataclass(frozen=True)
class Sample:
    """A bundled test clip and what it says."""

    key: str  # pill, visit, gardening, silence
    language: str
    file: str
    text: str


def samples() -> list[Sample]:
    """The bundled clips: the three demo sentences in English and Italian, and one of silence."""
    from contextcue.agent.demo import SCENARIOS

    out: list[Sample] = []
    for key, sc in zip(("pill", "visit", "gardening"), SCENARIOS, strict=True):
        out.append(Sample(key, "en", f"{key}_en.wav", sc.text))
        out.append(Sample(key, "it", f"{key}_it.wav", sc.text_it))
    out.append(Sample("silence", "en", "silence.wav", ""))
    return out


def sample_path(sample: Sample) -> str:
    return str(resources.files("contextcue.voice") / "samples" / sample.file)


def _similarity(a: Any, b: Any) -> float:
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    x, y = a[:n].astype(np.float64), b[:n].astype(np.float64)
    den = float(np.linalg.norm(x) * np.linalg.norm(y))
    return float(x @ y) / den if den else 0.0


class SimulatedSTT:
    """Not speech recognition: recognises the bundled test clips by their sound envelope.

    Any other audio raises ``SpeechError("unrecognised")``. Use it for a
    reproducible demo and for tests; use :class:`WhisperSTT` for real speech.
    """

    name = "simulated (bundled test clips only)"
    simulated = True

    #: Envelopes must be this similar, and durations within this ratio.
    MIN_SIMILARITY = 0.97
    MAX_DURATION_RATIO = 1.08

    def __init__(self) -> None:
        self._known: list[tuple[Sample, Any, float]] = []
        for s in samples():
            if not s.text:
                continue
            clip = AudioClip.from_file(sample_path(s))
            self._known.append((s, clip.envelope(), clip.duration))

    def transcribe(self, clip: AudioClip, language: str | None = None) -> Transcript:
        env = clip.envelope()
        best: tuple[float, Sample | None] = (0.0, None)
        for s, known, duration in self._known:
            ratio = max(duration, clip.duration) / max(min(duration, clip.duration), 1e-6)
            if ratio > self.MAX_DURATION_RATIO:
                continue
            sim = _similarity(env, known)
            if sim > best[0]:
                best = (sim, s)
        sim, match = best
        if match is None or sim < self.MIN_SIMILARITY:
            raise SpeechError(
                "unrecognised", "the simulated recogniser only knows the bundled test clips; use local Whisper"
            )
        return Transcript(text=match.text, language=match.language, provider=self.name, simulated=True)
