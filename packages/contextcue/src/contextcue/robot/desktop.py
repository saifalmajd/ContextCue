"""This computer as the robot: its speaker for the voice, its microphone (optional) for the user.

Playback uses the system player (``afplay`` on macOS, ``aplay`` or ``paplay`` on
Linux). Recording needs the optional ``sounddevice`` package; without it,
:meth:`DesktopRobot.listen` raises :class:`MicrophoneUnavailable`, and clips can
be given on the command line instead. Nothing is recorded except while
``listen`` runs, and the reply file is deleted as soon as it has played.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from contextcue.robot.base import MicrophoneUnavailable, RobotDisconnected
from contextcue.voice.audio import STT_RATE, AudioClip


class DesktopRobot:
    name = "desktop"
    simulated = False

    def __init__(
        self,
        states: list[str] | None = None,
        capabilities: list[str] | None = None,
        play: bool = True,
        inbox: list[AudioClip] | None = None,
    ) -> None:
        self._states = list(states or [])
        self._capabilities = list(capabilities or ["speech", "display", "audio_playback"])
        self._play = play
        self._player = shutil.which("afplay") or shutil.which("paplay") or shutil.which("aplay")
        self._proc: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._connected = False
        self._inbox = inbox  # clips to use instead of the microphone, e.g. from --audio
        self.spoken: list[str] = []

    def connect(self) -> None:
        if self._play and self._player is None:
            raise RobotDisconnected("no audio player found (afplay, paplay or aplay)")
        self._connected = True

    def disconnect(self) -> None:
        self.stop()
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def capabilities(self) -> list[str]:
        return list(self._capabilities)

    def states(self) -> list[str]:
        return list(self._states)

    def listen(self, timeout: float) -> AudioClip | None:
        if not self._connected:
            raise RobotDisconnected("not connected")
        if self._inbox is not None:
            return self._inbox.pop(0) if self._inbox else None
        try:
            import sounddevice as sd  # type: ignore[import-not-found, unused-ignore]
        except ImportError as err:
            raise MicrophoneUnavailable("recording needs 'pip install sounddevice'; or pass --audio FILE") from err
        try:
            data: Any = sd.rec(int(timeout * STT_RATE), samplerate=STT_RATE, channels=1, dtype="float32")
            sd.wait()
        except Exception as err:  # no device, permission refused
            raise MicrophoneUnavailable(str(err)) from err
        return AudioClip.from_array(STT_RATE, data)

    def speak(self, clip: AudioClip, text: str) -> None:
        if not self._connected:
            raise RobotDisconnected("not connected")
        self.spoken.append(text)
        if not self._play or self._player is None:
            return
        with tempfile.TemporaryDirectory(prefix="contextcue-say-") as tmp:
            path = Path(tmp) / "reply.wav"
            path.write_bytes(clip.to_wav_bytes())
            with self._lock:
                self._proc = subprocess.Popen([self._player, str(path)])
            try:
                self._proc.wait(timeout=clip.duration + 10)
            except subprocess.TimeoutExpired:
                self.stop()
            finally:
                with self._lock:
                    self._proc = None

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:  # never raise from a safe stop
                proc.kill()
