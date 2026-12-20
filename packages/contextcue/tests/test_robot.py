"""Robot adapters: a supervised listen → decide → speak → stop turn, on the simulator and the desktop adapter."""

from __future__ import annotations

import json
from typing import Any

import pytest

pytest.importorskip("numpy", reason="the robot tests need the [ui] or [voice] extra")

from contextcue import Engine, MemoryStore
from contextcue.agent.demo import scripted_llm
from contextcue.robot import (
    DesktopRobot,
    RobotAdapter,
    RobotDisconnected,
    SimulatedRobot,
    supervised_turn,
)
from contextcue.robot.cli import main as robot_main
from contextcue.ui.session import Services, new_session
from contextcue.voice import AudioClip, Limits, SimulatedSTT, SimulatedTTS, Voice
from contextcue.voice.stt import sample_path, samples


def _clip(name: str) -> AudioClip:
    return AudioClip.from_file(sample_path(next(s for s in samples() if s.file == name)))


def _services() -> Services:
    llm = scripted_llm()
    return Services(
        engine=Engine(MemoryStore.from_seed()),
        llm_factory=lambda m: llm,
        voice=Voice(SimulatedSTT(), SimulatedTTS(), Limits()),
    )


def test_adapters_follow_the_protocol() -> None:
    assert isinstance(SimulatedRobot(), RobotAdapter)
    assert isinstance(DesktopRobot(play=False), RobotAdapter)
    # ContextCue never moves the robot: no adapter offers a movement call.
    for cls in (SimulatedRobot, DesktopRobot):
        assert not [m for m in dir(cls) if any(w in m for w in ("move", "drive", "goto", "navigate", "turn_"))]


def test_a_full_supervised_turn_on_the_simulator() -> None:
    services = _services()
    robot = SimulatedRobot(inbox=[_clip("pill_en.wav")])
    report = supervised_turn(robot, services, new_session(services))
    assert report.status == "ok" and report.simulated and report.stopped
    assert [s.name for s in report.steps] == ["connect", "state", "listen", "decide", "speak", "stop"]
    assert report.voice is not None and report.voice.turn.strategy.id == "remind_medication"
    assert robot.spoken and robot.spoken[0].text == report.spoken
    assert robot.events[-2:] == ["spoke", "stopped"]


def test_the_robot_state_feeds_the_decision() -> None:
    services = _services()
    session = new_session(services)
    robot = SimulatedRobot(inbox=[_clip("gardening_en.wav")], robot_states=["low_battery"])
    report = supervised_turn(robot, services, session)
    assert session.states == ["low_battery"]
    turn = report.voice.turn  # type: ignore[union-attr]
    walk = next(c for c in turn.decision.alternatives if c.id == "suggest_walk")
    assert walk.verdict == "excluded" and turn.strategy.id == "acknowledge_choice"


@pytest.mark.parametrize("step", ["connect", "listen", "speak"])
def test_a_disconnect_stops_safely_at_any_step(step: str) -> None:
    services = _services()
    robot = SimulatedRobot(inbox=[_clip("visit_en.wav")], disconnect_at=step)
    report = supervised_turn(robot, services, new_session(services))
    assert report.status == "disconnected" and report.stopped and robot.stops == 1
    assert not robot.spoken and not robot.connected


def test_the_operator_can_veto_the_reply() -> None:
    services = _services()
    robot = SimulatedRobot(inbox=[_clip("visit_it.wav")])
    seen: list[str] = []
    report = supervised_turn(robot, services, new_session(services), approve=lambda r: seen.append(r) or False)
    assert report.status == "not_approved" and not robot.spoken and report.stopped
    assert seen and seen[0].startswith("Mi dispiace")


def test_nothing_heard_makes_no_decision() -> None:
    services = _services()
    session = new_session(services)
    robot = SimulatedRobot(inbox=[])  # listen returns nothing
    report = supervised_turn(robot, services, session)
    assert report.status == "no_audio" and session.last_turn is None
    assert robot.spoken and "didn't" in robot.spoken[0].text  # it tells the user


def test_a_failing_safe_stop_is_reported() -> None:
    class Stubborn(SimulatedRobot):
        def stop(self) -> None:
            raise RuntimeError("motor controller busy")

    services = _services()
    report = supervised_turn(Stubborn(inbox=[_clip("pill_en.wav")]), services, new_session(services))
    assert not report.stopped and any("safe stop raised" in w for w in report.warnings)


def test_desktop_adapter_without_a_microphone() -> None:
    pytest.importorskip("numpy")
    services = _services()
    robot = DesktopRobot(play=False)
    try:
        import sounddevice  # noqa: F401

        pytest.skip("sounddevice is installed: this machine may have a microphone")
    except ImportError:
        pass
    report = supervised_turn(robot, services, new_session(services))
    assert report.status == "no_microphone" and report.stopped


def test_desktop_adapter_with_a_given_clip_and_no_playback() -> None:
    services = _services()
    robot = DesktopRobot(play=False, inbox=[_clip("gardening_it.wav")])
    report = supervised_turn(robot, services, new_session(services))
    assert report.status == "ok" and not report.simulated
    assert robot.spoken == [report.spoken] and report.spoken.startswith("Certo")
    with pytest.raises(RobotDisconnected):
        DesktopRobot(play=False).speak(AudioClip.silence(0.1), "x")


def test_cli_runs_scripted_turns(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--offline-demo", "--stt", "simulated", "--tts", "simulated", "--yes", "--json"]
    assert robot_main([*args, "--sample", "pill_en", "--sample", "visit_it"]) == 0
    reports: list[dict[str, Any]] = [json.loads(x) for x in capsys.readouterr().out.splitlines()[1:]]
    assert [r["strategy"] for r in reports] == ["remind_medication", "suggest_video_call_family"]
    assert all(r["simulated"] and r["stopped"] for r in reports)

    assert robot_main([*args, "--sample", "visit_en", "--disconnect-at", "listen"]) == 2
    out = capsys.readouterr().out.splitlines()[1:]
    assert json.loads(out[0])["status"] == "disconnected"


def test_cli_refuses_unknown_samples() -> None:
    with pytest.raises(SystemExit):
        robot_main(["--offline-demo", "--stt", "simulated", "--yes", "--sample", "nope"])
