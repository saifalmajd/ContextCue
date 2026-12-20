"""``contextcue-robot``: supervised listen → decide → speak → stop turns on a robot adapter.

    contextcue-robot --offline-demo --sample pill_en                 # simulator, bundled clip, scripted LLM
    contextcue-robot --offline-demo --sample gardening_it --states low_battery
    contextcue-robot --offline-demo --sample visit_en --disconnect-at speak
    contextcue-robot --adapter desktop --stt whisper --audio my.wav  # this computer's speaker, real Whisper

Each turn waits for the operator (Enter to start, y/n before the robot speaks)
unless ``--yes`` is given. Ctrl-C at any point stops the robot safely.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from contextcue.robot.base import RobotAdapter
from contextcue.robot.desktop import DesktopRobot
from contextcue.robot.simulator import DISCONNECT_POINTS, SimulatedRobot
from contextcue.robot.supervisor import RobotTurnReport, supervised_turn
from contextcue.voice import STT_CHOICES, TTS_CHOICES, AudioClip


def _clips(args: argparse.Namespace) -> list[AudioClip]:
    from contextcue.voice.stt import sample_path, samples

    known = {s.file.removesuffix(".wav"): s for s in samples()}
    out = []
    for key in args.sample or []:
        if key not in known:
            raise SystemExit(f"error: unknown sample {key!r}; choose from {', '.join(sorted(known))}")
        out.append(AudioClip.from_file(sample_path(known[key])))
    out += [AudioClip.from_file(p) for p in args.audio or []]
    return out


def _robot(args: argparse.Namespace, clips: list[AudioClip]) -> RobotAdapter:
    states = [s for s in (args.states or "").split(",") if s]
    if args.adapter == "sim":
        return SimulatedRobot(inbox=clips, robot_states=states, disconnect_at=args.disconnect_at)
    return DesktopRobot(states=states, inbox=clips or None)


def _render(report: RobotTurnReport) -> str:
    kind = "SIMULATED" if report.simulated else "on device"
    lines = [f"== {report.robot} ({kind}): {report.status}"]
    for s in report.steps:
        mark = "ok " if s.ok else "-- "
        lines.append(f"  {mark}{s.name:<10} {s.detail}" + (f"  [{s.seconds:.2f} s]" if s.seconds else ""))
    if report.voice and report.voice.transcript:
        lines.append(f'  heard       "{report.voice.transcript.text}" ({report.voice.transcript.provider})')
    turn = report.voice.turn if report.voice else None
    if turn is not None and turn.strategy:
        by = turn.selection.chosen_by if turn.selection else "engine"
        lines.append(f"  strategy    {turn.strategy.id} (chosen by {by})")
        excluded = [c.id for c in turn.decision.alternatives if c.verdict == "excluded" and c.type != "maladaptive"]
        if excluded:
            lines.append(f"  excluded    {', '.join(excluded)}")
    if report.spoken:
        lines.append(f'  robot said  "{report.spoken}"')
    lines += [f"  warning     {w}" for w in report.warnings]
    lines.append(f"  safe stop   {'done' if report.stopped else 'FAILED'}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="contextcue-robot", description="Supervised voice turns on a robot adapter.")
    p.add_argument("--adapter", choices=["sim", "desktop"], default="sim")
    p.add_argument("--sample", action="append", help="bundled test clip, e.g. pill_en, visit_it (repeatable)")
    p.add_argument("--audio", action="append", help="WAV file the user 'says' (repeatable)")
    p.add_argument("--states", default="", help="robot states, comma separated, e.g. low_battery")
    p.add_argument("--disconnect-at", choices=DISCONNECT_POINTS, help="simulator: drop the connection at this step")
    p.add_argument("--turns", type=int, default=0, help="number of turns (default: one per clip, or 1)")
    p.add_argument("--listen-seconds", type=float, default=8.0)
    p.add_argument("--stt", choices=STT_CHOICES, default="auto")
    p.add_argument("--tts", choices=TTS_CHOICES, default="auto")
    p.add_argument("--store", choices=["memory", "neo4j"], default="memory")
    p.add_argument("--offline-demo", action="store_true", help="scripted LLM that knows the three demo sentences")
    p.add_argument("--yes", action="store_true", help="do not ask the operator before each turn and reply")
    p.add_argument("--json", action="store_true", help="print each report as JSON")
    args = p.parse_args(argv)

    from contextcue.ui.app import make_services
    from contextcue.ui.session import new_session

    stt = "simulated" if args.stt == "off" else args.stt
    services = make_services(args.store, None, args.offline_demo, stt, args.tts)
    if not services.llm_available:
        raise SystemExit("error: no LLM configured; set GEMINI_API_KEY or CONTEXTCUE_LLM, or use --offline-demo")
    clips = _clips(args)
    robot = _robot(args, clips)
    turns = args.turns or max(1, len(clips))
    session = new_session(services)
    voice = services.voice
    assert voice is not None
    print(f"robot: {robot.name} ({'SIMULATED' if robot.simulated else 'on device'}) · speech: {voice.describe()}")

    def ask(question: str) -> bool:
        if args.yes:
            return True
        return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes", "s", "si", "sì")

    code = 0
    try:
        for i in range(turns):
            if not ask(f"turn {i + 1}/{turns}: start listening?"):
                break
            report = supervised_turn(
                robot,
                services,
                session,
                listen_seconds=args.listen_seconds,
                approve=lambda reply: ask(f'the robot will say: "{reply}". Speak?'),
            )
            print(json.dumps(report.as_dict(), ensure_ascii=False) if args.json else _render(report))
            if report.status == "disconnected":
                code = 2
                break
    except KeyboardInterrupt:
        print("\ninterrupted: stopping the robot")
        code = 130
    finally:
        robot.stop()
        if robot.connected:
            robot.disconnect()
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
