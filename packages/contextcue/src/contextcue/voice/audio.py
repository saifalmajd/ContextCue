"""Audio clips in memory: load, convert, check for silence.

Everything here works on mono float32 samples in [-1, 1]. Nothing is written to
disk: a clip is read once and kept in memory for the length of a turn.
"""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

#: Sample rate the speech-to-text providers expect.
STT_RATE = 16_000


@dataclass(frozen=True)
class AudioClip:
    """Mono audio: float32 samples in [-1, 1] at ``rate`` Hz."""

    samples: Any  # numpy.ndarray, float32, one dimension
    rate: int

    @property
    def duration(self) -> float:
        return float(len(self.samples)) / self.rate if self.rate else 0.0

    # ------------------------------------------------------------------ build

    @classmethod
    def from_array(cls, rate: int, data: Any) -> AudioClip:
        """From any numpy array: int16, int32 or float, mono or (frames, channels)."""
        arr = np.asarray(data)
        if arr.ndim == 2:
            arr = arr.mean(axis=1) if arr.shape[1] <= 8 else arr.mean(axis=0)
        if arr.dtype.kind == "i":
            arr = arr.astype(np.float32) / float(np.iinfo(arr.dtype).max)
        elif arr.dtype.kind == "u":
            info = np.iinfo(arr.dtype)
            arr = (arr.astype(np.float32) - (info.max + 1) / 2) / ((info.max + 1) / 2)
        arr = np.clip(arr.astype(np.float32), -1.0, 1.0)
        return cls(samples=arr, rate=int(rate))

    @classmethod
    def from_wav_bytes(cls, data: bytes) -> AudioClip:
        with wave.open(io.BytesIO(data), "rb") as w:
            rate, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
            raw = w.readframes(w.getnframes())
        dtype = {1: np.uint8, 2: np.int16, 4: np.int32}.get(width)
        if dtype is None:
            raise ValueError(f"unsupported WAV sample width: {width} bytes")
        arr: np.ndarray = np.frombuffer(raw, dtype=dtype)  # 1-D, or 2-D after the reshape below
        if channels > 1:
            arr = arr.reshape(-1, channels)
        return cls.from_array(rate, arr)

    @classmethod
    def from_file(cls, path: str | Path) -> AudioClip:
        """A WAV file. Other formats need ``ffmpeg`` on the PATH; the file is only read."""
        p = Path(path)
        data = p.read_bytes()
        if data[:4] == b"RIFF":
            return cls.from_wav_bytes(data)
        return cls.from_wav_bytes(_ffmpeg_to_wav(p))

    @classmethod
    def silence(cls, seconds: float, rate: int = STT_RATE) -> AudioClip:
        return cls(np.zeros(int(seconds * rate), dtype=np.float32), rate)

    # ------------------------------------------------------------------ convert

    def resample(self, rate: int) -> AudioClip:
        """Linear resampling; good enough for speech recognition."""
        if rate == self.rate or len(self.samples) == 0:
            return self if rate == self.rate else AudioClip(self.samples, rate)
        n = round(len(self.samples) * rate / self.rate)
        x_old = np.linspace(0.0, 1.0, num=len(self.samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=n, endpoint=False)
        return AudioClip(np.interp(x_new, x_old, self.samples).astype(np.float32), rate)

    def to_int16(self) -> Any:
        return (np.clip(self.samples, -1.0, 1.0) * 32767).astype(np.int16)

    def to_wav_bytes(self) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(self.to_int16().tobytes())
        return buf.getvalue()

    def for_gradio(self) -> tuple[int, Any]:
        """``(rate, int16 array)``, the value a ``gr.Audio`` output takes."""
        return self.rate, self.to_int16()

    # ------------------------------------------------------------------ inspect

    def rms(self) -> float:
        if len(self.samples) == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(self.samples, dtype=np.float64))))

    def envelope(self, frame_seconds: float = 0.05) -> Any:
        """RMS per frame, at 16 kHz: a coarse fingerprint of the clip that survives re-encoding."""
        x = self.resample(STT_RATE).samples
        step = max(1, int(STT_RATE * frame_seconds))
        n = len(x) // step
        if n == 0:
            return np.zeros(0, dtype=np.float32)
        frames = x[: n * step].reshape(n, step)
        return np.sqrt(np.mean(np.square(frames, dtype=np.float64), axis=1)).astype(np.float32)


#: RMS below this counts as silence (about -46 dBFS).
SILENCE_RMS = 0.005


def is_silent(clip: AudioClip, threshold: float = SILENCE_RMS) -> bool:
    """True when no frame of the clip rises above ``threshold``."""
    env = clip.envelope()
    return len(env) == 0 or float(env.max()) < threshold


def _ffmpeg_to_wav(path: Path) -> bytes:
    import shutil
    import subprocess

    exe = shutil.which("ffmpeg")
    if exe is None:
        raise ValueError(f"{path.name}: only WAV is supported without ffmpeg")
    out = subprocess.run(
        [exe, "-nostdin", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(STT_RATE), "-f", "wav", "-"],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if out.returncode != 0:
        raise ValueError(f"{path.name}: cannot decode audio: {out.stderr.decode(errors='replace')[:200]}")
    return out.stdout
