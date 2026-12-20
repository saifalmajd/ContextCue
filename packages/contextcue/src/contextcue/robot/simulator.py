"""A simulated robot: everything happens in memory, nothing moves, nothing is played aloud.

It plays back queued audio clips as what the user says, keeps what the robot
"said", and can lose its connection at a chosen step, so a supervised turn can be
tested end to end, including a disconnect.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from contextcue.robot.base import RobotDisconnected
from contextcue.voice.audio import AudioClip

#: Steps at which the simulator can drop the connection.
DISCONNECT_POINTS = ("connect", "listen", "speak")


@dataclass
class Spoken:
    text: str
    seconds: float


@dataclass
class SimulatedRobot:
    """``inbox``: clips the user "says", one per ``listen``. ``disconnect_at``: drop the link at that step."""

    inbox: list[AudioClip] = field(default_factory=list)
    robot_states: list[str] = field(default_factory=list)
    robot_capabilities: list[str] = field(
        default_factory=lambda: ["speech", "display", "audio_playback", "video_call", "reminder_scheduling"]
    )
    disconnect_at: str | None = None
    name: str = "simulator"
    simulated: bool = True
    spoken: list[Spoken] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    stops: int = 0
    _connected: bool = False

    def __post_init__(self) -> None:
        if self.disconnect_at not in (None, *DISCONNECT_POINTS):
            raise ValueError(f"disconnect_at must be one of {DISCONNECT_POINTS}")

    def queue(self, clips: Iterable[AudioClip]) -> None:
        self.inbox.extend(clips)

    def _check(self, step: str) -> None:
        if self.disconnect_at == step:
            self._connected = False
            self.events.append(f"disconnected during {step}")
            raise RobotDisconnected(f"simulated disconnect during {step}")
        if not self._connected:
            raise RobotDisconnected(f"not connected ({step})")

    def connect(self) -> None:
        self._connected = True
        self._check("connect")
        self.events.append("connected")

    def disconnect(self) -> None:
        self._connected = False
        self.events.append("disconnected")

    @property
    def connected(self) -> bool:
        return self._connected

    def capabilities(self) -> list[str]:
        return list(self.robot_capabilities)

    def states(self) -> list[str]:
        return list(self.robot_states)

    def listen(self, timeout: float) -> AudioClip | None:
        self._check("listen")
        self.events.append("listened")
        return self.inbox.pop(0) if self.inbox else None

    def speak(self, clip: AudioClip, text: str) -> None:
        self._check("speak")
        self.spoken.append(Spoken(text, clip.duration))
        self.events.append("spoke")

    def stop(self) -> None:
        self.stops += 1
        self.events.append("stopped")
