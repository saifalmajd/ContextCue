"""The call page's server: a WebSocket per call, the page itself, and the console.

The browser listens only while a call is on. It decides when the user has
finished speaking (voice activity detection) and sends that utterance as 16 kHz
16-bit mono PCM. The server transcribes it, runs one :func:`call_turn`, and
sends back the reply as text, then as audio one sentence at a time, so the robot
starts talking as soon as its first sentence is ready. When the user talks over
the robot, the browser stops the audio and the server drops the rest of the turn.

Nothing is written to disk: audio and text live in memory for the turn, and the
last few exchanges for the call (so replies follow on), and are gone when the
call ends.

Messages from the browser::

    binary                                  an utterance: 16 kHz int16 mono PCM
    {"type": "hello", "language": "it"}     the page's language, for typed text
    {"type": "text", "text": "..."}         typed instead of spoken
    {"type": "sample", "key": "pill_it"}    a bundled test clip, as if spoken
    {"type": "interrupt"}                   the user talked over the robot
    {"type": "feedback", "outcome": "accepted" | "declined"}
    {"type": "settings", "states": [...] | null, "preset": "nature"}   this call only; the graph is not changed

Messages to the browser::

    {"type": "state", "state": "thinking"}
    {"type": "ignored", "reason": "silence" | "empty"}   nothing to answer; keep listening
    {"type": "user", "text", "language"}                 what was heard
    {"type": "robot", "text", "language", "detail"}      the reply, and what was decided
    {"type": "sentence", "index", "text"}                the sentence whose audio comes next (for captions)
    {"type": "timing", "hear_ms", "think_ms", "voice_ms", "total_ms"}   how long the turn took, at its first audio
    binary                                               one sentence of the reply, WAV
    {"type": "done"}                                     the reply is complete
    {"type": "notice", "text"}                           e.g. feedback saved
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import re
import threading
import time
from collections.abc import Sequence
from importlib import resources
from typing import Any

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from contextcue.agent import AgentTurn, ChatTurn, LLMOutputError, LLMUnavailableError
from contextcue.agent.demo import OutsideScriptError
from contextcue.agent.steps import CHAT_FALLBACK
from contextcue.ui.names import name, reason
from contextcue.ui.session import (
    INTEREST_PRESETS,
    Services,
    apply_interests,
    call_turn,
    graph_states,
    new_session,
    preset_interests,
    record_feedback,
)
from contextcue.voice import AudioClip, SpeechError, VoiceStatus, is_silent, message
from contextcue.voice.audio import STT_RATE
from contextcue.voice.stt import sample_path, samples

log = logging.getLogger("contextcue.call")

HISTORY = 6  # exchanges kept for the wording of the next reply
LANGUAGES = ("en", "it")


def split_sentences(text: str) -> list[str]:
    """The reply in sentences, so the first can be spoken while the next is synthesised.

    Very short pieces ("Oh!") are joined to the next sentence, which sounds more natural.
    """
    parts = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", text.strip()) if p.strip()]
    out: list[str] = []
    carry = ""
    for part in parts:
        piece = f"{carry} {part}".strip()
        if len(piece.split()) < 3:
            carry = piece
            continue
        out.append(piece)
        carry = ""
    if carry:
        if out:
            out[-1] = f"{out[-1]} {carry}"
        else:
            out.append(carry)
    return out


def same_origin(origin: str | None, host: str | None) -> bool:
    """A browser's WebSocket must come from this page. Clients that send no Origin (scripts, tests) are allowed."""
    if origin is None:
        return True
    from urllib.parse import urlsplit

    return bool(host) and urlsplit(origin).netloc == host


def _sample_keys() -> dict[str, Any]:
    return {f"{s.key}_{s.language}": s for s in samples()}


def turn_detail(turn: AgentTurn | ChatTurn, language: str = "en") -> dict[str, Any]:
    """What the page shows under the reply: what was decided, and why, in the page's language."""
    if isinstance(turn, ChatTurn):
        return {"kind": "small_talk", "reading": turn.reading}
    excluded = [
        {
            "id": c.id,
            "description": name("strategy", c.id, language, c.name),
            "why": "; ".join(reason(f, language) for f in c.exclusions),
        }
        for c in turn.decision.alternatives
        if c.verdict == "excluded" and c.type != "maladaptive"
    ]
    emotion = turn.decision.trace.resolved.robot_emotion
    return {
        "kind": "decision",
        "event": turn.context.event.type,
        "strategy": turn.strategy.id if turn.strategy else None,
        "description": name("strategy", turn.strategy.id, language, turn.strategy.name) if turn.strategy else None,
        "chosen_by": turn.selection.chosen_by if turn.selection else None,
        "robot_emotion": emotion.id if emotion else None,
        "robot_emotion_label": name("emotion", emotion.id, language) if emotion else None,
        "excluded": excluded,
        "explanation": turn.explanation,
    }


class Timing:
    """How long the parts of one turn took: hearing, thinking, and the first sentence of the voice."""

    def __init__(self) -> None:
        self.start = time.perf_counter()
        self.marks: dict[str, float] = {}

    def mark(self, step: str) -> None:
        self.marks[step] = time.perf_counter()

    def report(self) -> dict[str, int | None]:
        def ms(a: float | None, b: float | None) -> int | None:
            return None if a is None or b is None else round((b - a) * 1000)

        hear = self.marks.get("hear")
        think = self.marks.get("think")
        voice = self.marks.get("voice")
        return {
            "hear_ms": ms(self.start, hear),
            "think_ms": ms(hear or self.start, think),
            "voice_ms": ms(think, voice),
            "total_ms": ms(self.start, voice or think),
        }


class Call:
    """One call: its session, its recent exchanges, and the turn in progress."""

    def __init__(self, services: Services, ws: WebSocket) -> None:
        self.services = services
        self.ws = ws
        self.session = new_session(services)
        self.history: list[tuple[str, str]] = []
        self.declined: set[str] = set()  # what the user said no to in this call: never proposed again
        self.language = "en"
        self.task: asyncio.Task[None] | None = None
        self.cancel = threading.Event()

    async def send(self, **msg: Any) -> None:
        await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    async def interrupt(self) -> None:
        """Stop the turn in progress: nothing more of it is sent."""
        self.cancel.set()
        if self.task is not None and not self.task.done():
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self.task
        self.task = None

    async def start(self, *, clip: AudioClip | None = None, text: str | None = None) -> None:
        await self.interrupt()
        self.cancel = threading.Event()
        self.task = asyncio.create_task(self._turn(clip, text, self.cancel))

    async def settings(self, states: Any, preset: Any, model: Any = None) -> None:
        """The robot's state and interests, and the language model, for this call only (the graph is not changed)."""
        from contextcue.agent.providers import allowed
        from contextcue.seed import STATES

        known = {str(st["id"]) for st in STATES}
        if states is None or (isinstance(states, list) and set(map(str, states)) <= known):
            self.session.states = None if states is None else sorted(set(map(str, states)))
        if preset in INTEREST_PRESETS:
            apply_interests(self.session, preset, preset_interests(preset))
        if isinstance(model, str) and allowed(model):  # only what /api/info offers: never a key, never a path
            self.session.model = model
            self.session.use_llm = True
            llm = self.services.llm(model)  # built now: a model that starts processes ahead of time has them ready
            prewarm = getattr(llm, "prewarm", None)
            if callable(prewarm):
                prewarm()
        await self.send(
            type="settings",
            states=self.session.states
            if self.session.states is not None
            else graph_states(self.services, self.session),
            preset=self.session.preset,
            **llm_flags(self.services, self.session.model),
        )

    async def feedback(self, outcome: str) -> None:
        load = "positive" if outcome == "accepted" else "neutral"
        note = record_feedback(self.services, self.session, outcome, load, self.language)
        await self.send(type="notice", text=note)

    # ------------------------------------------------------------------ one turn

    async def _turn(self, clip: AudioClip | None, text: str | None, cancel: threading.Event) -> None:
        voice = self.services.voice
        limits = voice.limits if voice else None
        language = self.language
        clock = Timing()
        try:
            if clip is not None:
                if voice is None or limits is None:
                    await self._say(VoiceStatus.NO_AUDIO, language, cancel)
                    return
                if clip.duration > limits.max_clip:
                    await self._say(VoiceStatus.TOO_LONG, language, cancel)
                    return
                if is_silent(clip):  # a cough or a door: stay quiet and keep listening
                    await self.send(type="ignored", reason="silence")
                    return
                await self.send(type="state", state="thinking")
                heard = await asyncio.wait_for(asyncio.to_thread(voice.stt.transcribe, clip, None), limits.transcribe)
                text = heard.text.strip()
                clock.mark("hear")
                if heard.language in LANGUAGES:
                    language = heard.language
                if not text:
                    await self.send(type="ignored", reason="empty")
                    return
                await self.send(type="user", text=text, language=language)
            else:
                await self.send(type="state", state="thinking")
            assert text is not None
            respond_limit = limits.respond if limits else 120.0
            turn = await asyncio.wait_for(
                asyncio.to_thread(
                    call_turn, self.services, self.session, text, list(self.history), sorted(self.declined)
                ),
                respond_limit,
            )
            clock.mark("think")
            if isinstance(turn, AgentTurn):
                self.declined.update(turn.context.declined_activities)
            reply = turn.reply.strip() or CHAT_FALLBACK[language]
            self.history = [*self.history, (text, reply)][-HISTORY:]
            await self.send(type="robot", text=reply, language=language, detail=turn_detail(turn, self.language))
            await self._speak(reply, language, cancel, clock)
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            await self._say(VoiceStatus.TIMEOUT, language, cancel)
        except LLMUnavailableError:
            await self._say(VoiceStatus.LLM_UNAVAILABLE, language, cancel)
        except OutsideScriptError:
            await self._say(VoiceStatus.OUT_OF_SCRIPT, language, cancel)
        except (SpeechError, LLMOutputError):
            await self._say(VoiceStatus.STT_FAILED, language, cancel)
        except Exception:
            log.exception("call turn failed")
            await self._say(VoiceStatus.ERROR, language, cancel)

    async def _say(self, status: VoiceStatus, language: str, cancel: threading.Event) -> None:
        text = message(status, language)
        await self.send(type="robot", text=text, language=language, detail={"kind": "status", "status": status.value})
        await self._speak(text, language, cancel)

    async def _speak(self, text: str, language: str, cancel: threading.Event, clock: Timing | None = None) -> None:
        voice = self.services.voice
        tts = voice.tts if voice else None
        limit = voice.limits.synthesize if voice else 20.0
        if tts is not None:
            for index, sentence in enumerate(split_sentences(text)):
                if cancel.is_set():
                    return
                try:
                    audio = await asyncio.wait_for(asyncio.to_thread(tts.synthesize, sentence, language), limit)
                except (SpeechError, TimeoutError) as err:  # the reply stays on screen
                    await self.send(type="notice", text=f"speech output failed: {err}")
                    break
                if cancel.is_set():
                    return
                await self.send(type="sentence", index=index, text=sentence)
                await self.ws.send_bytes(audio.to_wav_bytes())
                if index == 0 and clock is not None:
                    clock.mark("voice")
                    await self.send(type="timing", **clock.report())
        if tts is None and clock is not None:
            await self.send(type="timing", **clock.report())
        await self.send(type="done")


# --------------------------------------------------------------------------- the app


def _static(name: str) -> Any:
    return resources.files("contextcue.call") / "static" / name


def llm_flags(services: Services, model: str | None) -> dict[str, Any]:
    """The model a call uses, as the page shows it: its name, whether it is scripted, whether words leave here."""
    from contextcue.agent.providers import describe_spec, is_spec

    if is_spec(model):
        flags = describe_spec(model)
        return {"model": model, "llm_name": model, "llm_scripted": flags["scripted"], "llm_hosted": flags["hosted"]}
    llm = services.llm(model) if services.llm_available else None
    return {
        "model": None,  # a model name for the configured providers (--llm auto): no choice in the settings matches it
        "llm_name": llm.name if llm else None,
        "llm_scripted": bool(llm and llm.name == "scripted-demo"),
        "llm_hosted": bool(llm and any(p in llm.name.lower() for p in ("gemini", "groq", "openrouter"))),
    }


def describe(services: Services) -> dict[str, Any]:
    """What the page shows about the providers (so simulated parts are labelled), and the settings it offers."""
    from contextcue.agent.providers import providers
    from contextcue.seed import STATES
    from contextcue.ui.i18n import t

    voice = services.voice
    llm = services.llm(services.default_model) if services.llm_available else None
    return {
        "stt": voice.stt.name if voice else None,
        "stt_simulated": bool(voice and voice.stt.simulated),
        "tts": voice.tts.name if voice and voice.tts else None,
        "tts_simulated": bool(voice and voice.tts and voice.tts.simulated),
        "llm": llm.name if llm else None,
        # whether replies are scripted, and whether the user's words leave the computer: the page says so
        **llm_flags(services, services.default_model),
        "providers": [p.as_dict() for p in providers()],
        "samples": [{"key": k, "language": s.language, "text": s.text} for k, s in _sample_keys().items() if s.text],
        "states": [
            {"id": str(st["id"]), "en": name("state", str(st["id"]), "en"), "it": name("state", str(st["id"]), "it")}
            for st in STATES
        ],
        "graph_states": graph_states(services, new_session(services)),
        "presets": [{"id": p, "en": t("en", f"preset_{p}"), "it": t("it", f"preset_{p}")} for p in INTEREST_PRESETS],
    }


def warm_up(services: Services) -> None:
    """Load the speech models before the first call, in the background."""

    def run() -> None:
        voice = services.voice
        if voice is None:
            return
        for provider in (voice.stt, voice.tts):
            loader = getattr(provider, "load", None) or getattr(provider, "_load", None)
            if loader is not None:
                try:
                    loader()
                except Exception:  # reported on the first turn instead
                    log.warning("could not load %s", getattr(provider, "name", provider), exc_info=True)

    threading.Thread(target=run, name="contextcue-warm-up", daemon=True).start()


def create_app(services: Services, *, console: bool = True) -> FastAPI:
    """The call page at ``/``, its WebSocket at ``/ws``, and the Gradio console at ``/console``."""
    app = FastAPI(title="ContextCue call", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def page() -> HTMLResponse:
        return HTMLResponse(_static("index.html").read_text(encoding="utf-8"))

    @app.get("/call.js")
    def script() -> Response:
        return Response(_static("call.js").read_text(encoding="utf-8"), media_type="text/javascript")

    @app.get("/call.css")
    def style() -> Response:
        return Response(_static("call.css").read_text(encoding="utf-8"), media_type="text/css")

    @app.get("/api/info")
    def info() -> JSONResponse:
        return JSONResponse({**describe(services), "console": console})

    @app.get("/api/samples/{key}.wav")
    def sample(key: str) -> Response:
        found = _sample_keys().get(key)
        if found is None:
            return JSONResponse({"error": "unknown sample"}, status_code=404)
        return FileResponse(sample_path(found), media_type="audio/wav")

    @app.websocket("/ws")
    async def ws_call(ws: WebSocket) -> None:
        if not same_origin(ws.headers.get("origin"), ws.headers.get("host")):
            await ws.close(code=1008)  # another web page must not drive the robot or write experiences
            return
        await ws.accept()
        call = Call(services, ws)
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    pcm = np.frombuffer(msg["bytes"][: len(msg["bytes"]) // 2 * 2], dtype=np.int16)
                    await call.start(clip=AudioClip(pcm.astype(np.float32) / 32768.0, STT_RATE))
                    continue
                data = json.loads(msg.get("text") or "{}")
                kind = data.get("type")
                if kind == "hello" and data.get("language") in LANGUAGES:
                    call.language = data["language"]
                elif kind == "text" and str(data.get("text", "")).strip():
                    await call.start(text=str(data["text"]).strip()[:500])
                elif kind == "sample" and data.get("key") in _sample_keys():
                    await call.start(clip=AudioClip.from_file(sample_path(_sample_keys()[data["key"]])))
                elif kind == "interrupt":
                    await call.interrupt()
                elif kind == "settings":
                    await call.settings(data.get("states"), data.get("preset"), data.get("model"))
                elif kind == "feedback" and data.get("outcome") in ("accepted", "declined"):
                    await call.feedback(data["outcome"])
        except WebSocketDisconnect:
            pass
        finally:
            await call.interrupt()  # the call is over: its audio and text go with it

    if console:
        import gradio as gr

        from contextcue.ui.app import CSS, build_app, make_theme

        app = gr.mount_gradio_app(app, build_app(services), path="/console", theme=make_theme(), css=CSS)
    return app


def main(argv: Sequence[str] | None = None) -> int:
    import uvicorn

    from contextcue.agent.providers import PROVIDER_IDS, is_spec
    from contextcue.ui.app import _voice_installed, make_services
    from contextcue.voice import TTS_CHOICES
    from contextcue.voice.tts import download_kokoro

    parser = argparse.ArgumentParser(prog="contextcue-call", description="Hands-free voice call with the robot.")
    parser.add_argument("--store", choices=["memory", "neo4j"], default=None)
    parser.add_argument(
        "--llm",
        default="auto",
        choices=["auto", *PROVIDER_IDS],
        help="language model: demo (scripted), claude (your Claude Code login), anthropic (Claude API), gemini, "
        "groq, openrouter, ollama (auto: the providers with a key in the environment, else demo). "
        "Others can be picked per call in the page's settings.",
    )
    parser.add_argument("--model", default=None, help="model for --llm, e.g. haiku for claude (default: its first)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7870)
    parser.add_argument(
        "--offline-demo",
        action="store_true",
        help="same as --llm demo: the three demo situations and canned small talk (no key)",
    )
    parser.add_argument("--stt", default="auto", choices=["auto", "whisper", "simulated"])
    parser.add_argument(
        "--tts",
        default="auto",
        choices=[c for c in TTS_CHOICES if c != "off"],
        help="voice (auto: Kokoro when downloaded, else macOS say, else espeak-ng, else a chime; "
        "gemini only when named: it sends the reply text to Google)",
    )
    parser.add_argument("--no-console", action="store_true", help="do not mount the Gradio console at /console")
    parser.add_argument(
        "--download-voice", action="store_true", help="download Kokoro's model (about 350 MB), then exit"
    )
    args = parser.parse_args(argv)
    if args.download_voice:
        print(f"Kokoro's model is in {download_kokoro()}")
        return 0
    stt = args.stt if _voice_installed() or args.stt == "simulated" else "simulated"
    llm = "demo" if args.offline_demo else args.llm
    services = make_services(args.store, args.model, False, stt, args.tts, llm=llm)
    if not services.llm_available and not is_spec(services.default_model):  # no key anywhere: the demo, not silence
        services = make_services(args.store, None, False, stt, args.tts, llm="demo")
        print("No language model configured: using the offline demo. Pick another in Settings, or see --help.")
    if services.voice is None:
        parser.error("voice is off")
    warm_up(services)
    app = create_app(services, console=not args.no_console)
    print(f"Call page: http://{args.host}:{args.port}/   console: http://{args.host}:{args.port}/console")
    print(f"Speech: {services.voice.describe()}")
    print(f"Language model: {services.default_model}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0
