"""Robot adapters: capabilities, state, audio in and out, and safe stop. No movement.

The core never imports this package. Only the simulator and the desktop adapter
ship until a target robot, its SDK and access are confirmed (``docs/robot.md``).
"""

from __future__ import annotations

from contextcue.robot.base import MicrophoneUnavailable, RobotAdapter, RobotDisconnected
from contextcue.robot.desktop import DesktopRobot
from contextcue.robot.simulator import SimulatedRobot
from contextcue.robot.supervisor import RobotTurnReport, Step, supervised_turn

__all__ = [
    "DesktopRobot",
    "MicrophoneUnavailable",
    "RobotAdapter",
    "RobotDisconnected",
    "RobotTurnReport",
    "SimulatedRobot",
    "Step",
    "supervised_turn",
]
