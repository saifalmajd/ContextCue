"""What ContextCue needs from a robot, and nothing more.

A robot adapter reports what the robot can do and what state it is in, records
one utterance when asked, plays audio, and stops safely. There is deliberately
no call that moves the robot: ContextCue decides how to *communicate*, and
movement stays under the robot's own controller and its operator.

The target robot, its SDK and access are not confirmed yet, so only the
simulator and a desktop adapter (this computer's microphone and speaker) ship.
A real robot needs one class with these methods; see ``docs/robot.md``.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from contextcue.voice.audio import AudioClip


class RobotDisconnected(RuntimeError):
    """The connection to the robot was lost. The turn stops; nothing is retried on its own."""


class MicrophoneUnavailable(RuntimeError):
    """The robot (or computer) has no usable microphone."""


@runtime_checkable
class RobotAdapter(Protocol):
    name: str
    simulated: bool

    def connect(self) -> None:
        """Open the connection. Raises :class:`RobotDisconnected` if the robot cannot be reached."""
        ...

    def disconnect(self) -> None: ...

    @property
    def connected(self) -> bool: ...

    def capabilities(self) -> list[str]:
        """Capability ids as in the graph (``speech``, ``display``, ``mobility``, ...)."""
        ...

    def states(self) -> list[str]:
        """Active RobotState ids as in the graph (``low_battery``, ``speaker_muted``, ...)."""
        ...

    def listen(self, timeout: float) -> AudioClip | None:
        """Record one utterance, at most ``timeout`` seconds. Only when called: never in the background.

        Returns None when nothing was recorded.
        """
        ...

    def speak(self, clip: AudioClip, text: str) -> None:
        """Play ``clip`` (``text`` is what it says, for a screen or a log)."""
        ...

    def stop(self) -> None:
        """Safe stop: end any playback or recording now. Must never raise, even when disconnected."""
        ...
