"""One supervised turn on a robot: listen → decide → speak → stop.

An operator starts each turn, can veto the reply before the robot says it, and
the turn always ends with the robot's safe stop, also when the connection drops.
The decision is the same voice turn as in the interface
(:func:`contextcue.ui.session.voice_chat_turn`), so the trace is the same too.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from contextcue.robot.base import MicrophoneUnavailable, RobotAdapter, RobotDisconnected
from contextcue.ui.session import Services, Session, voice_chat_turn
from contextcue.voice import VoiceResult


@dataclass
class Step:
    name: str
    ok: bool
    detail: str = ""
    seconds: float = 0.0


@dataclass
class RobotTurnReport:
    robot: str
    simulated: bool
    status: str = "ok"  # ok, disconnected, no_microphone, no_audio, voice_failed, not_approved
    steps: list[Step] = field(default_factory=list)
    voice: VoiceResult | None = None
    spoken: str = ""
    stopped: bool = False
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        turn = self.voice.turn if self.voice else None
        return {
            "robot": self.robot,
            "simulated": self.simulated,
            "status": self.status,
            "stopped": self.stopped,
            "steps": [s.__dict__ for s in self.steps],
            "heard": self.voice.transcript.text if self.voice and self.voice.transcript else None,
            "voice_status": str(self.voice.status) if self.voice else None,
            "strategy": turn.strategy.id if turn is not None and turn.strategy else None,
            "chosen_by": turn.selection.chosen_by if turn is not None and turn.selection else None,
            "spoken": self.spoken,
            "warnings": self.warnings,
        }


def supervised_turn(
    robot: RobotAdapter,
    services: Services,
    session: Session,
    *,
    listen_seconds: float = 8.0,
    approve: Callable[[str], bool] = lambda reply: True,
    observations: str = "",
) -> RobotTurnReport:
    """Run one turn. Never raises for robot or speech problems: the report says what happened."""
    report = RobotTurnReport(robot.name, robot.simulated)

    def step(name: str, ok: bool, detail: str = "", since: float | None = None) -> None:
        report.steps.append(Step(name, ok, detail, round(time.monotonic() - since, 3) if since else 0.0))

    try:
        t0 = time.monotonic()
        if not robot.connected:
            robot.connect()
        step("connect", True, since=t0)

        caps, states = robot.capabilities(), robot.states()
        graph = services.engine.store.get_robot(session.config.robot_id)
        missing = sorted(set(graph.capabilities) - set(caps)) if graph else []
        if missing:
            report.warnings.append(
                "the graph gives the robot capabilities this robot does not report: " + ", ".join(missing)
            )
        session.states = states  # the decision uses the robot's live state
        step("state", True, f"states={states or '-'} capabilities={caps}")

        t0 = time.monotonic()
        clip = robot.listen(listen_seconds)
        step("listen", clip is not None, f"{clip.duration:.1f} s" if clip else "nothing recorded", t0)

        t0 = time.monotonic()
        result = voice_chat_turn(services, session, clip, observations)
        report.voice = result
        step("decide", result.ok, f"{result.status}: {result.detail}".rstrip(": "), t0)
        if not result.ok:
            report.status = "no_audio" if result.status in ("no_audio", "silence") else "voice_failed"

        if not approve(result.reply_text):
            report.status = "not_approved"
            step("speak", False, "the operator vetoed the reply")
        elif result.reply_audio is not None:
            t0 = time.monotonic()
            robot.speak(result.reply_audio, result.reply_text)
            report.spoken = result.reply_text
            step("speak", True, result.reply_text, t0)
        else:
            step("speak", False, "no speech output configured; reply shown as text only")
    except RobotDisconnected as err:
        report.status = "disconnected"
        step("disconnect", False, str(err))
    except MicrophoneUnavailable as err:
        report.status = "no_microphone"
        step("listen", False, str(err))
    finally:
        try:
            robot.stop()
            report.stopped = True
        except Exception as err:  # a broken adapter: report it, never hide it
            report.warnings.append(f"safe stop raised: {err}")
        step("stop", report.stopped)
    return report
