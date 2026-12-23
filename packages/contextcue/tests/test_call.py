"""The call page: its WebSocket turn, sentence-by-sentence speech, interruptions, and the new voices."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("numpy", reason="the call tests need the [ui] extra")
pytest.importorskip("fastapi", reason="the call tests need the [ui] extra")

import numpy as np
from fastapi.testclient import TestClient

from contextcue import Engine, MemoryStore
from contextcue.agent import LLMUnavailableError, ScriptedLLM
from contextcue.agent.demo import SCENARIOS, scripted_llm
from contextcue.call import create_app, split_sentences
from contextcue.call.server import describe, warm_up
from contextcue.ui.session import Services
from contextcue.voice import (
    AudioClip,
    GeminiTTS,
    KokoroTTS,
    Limits,
    SimulatedSTT,
    SimulatedTTS,
    SpeechError,
    Voice,
    make_tts,
)
from contextcue.voice import tts as tts_module

# --------------------------------------------------------------------------- sentences


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Don't worry, it happens. Shall we take it now?", ["Don't worry, it happens.", "Shall we take it now?"]),
        ("Oh! I'm so sorry to hear that.", ["Oh! I'm so sorry to hear that."]),
        ("Va bene. Ok.", ["Va bene. Ok."]),
        ("Si figuri.", ["Si figuri."]),
        ("", []),
    ],
)
def test_split_sentences(text: str, expected: list[str]) -> None:
    assert split_sentences(text) == expected


# --------------------------------------------------------------------------- the WebSocket


class SlowTTS(SimulatedTTS):
    """A voice that takes a moment per sentence, so a turn can be interrupted while it speaks."""

    def __init__(self, seconds: float = 0.3) -> None:
        super().__init__()
        self.seconds = seconds
        self.spoken: list[str] = []

    def synthesize(self, text: str, language: str) -> AudioClip:
        time.sleep(self.seconds)
        self.spoken.append(text)
        return super().synthesize(text, language)


def _services(llm: Any = None, tts: Any = None, limits: Limits | None = None) -> Services:
    model = llm or scripted_llm()
    return Services(
        engine=Engine(MemoryStore.from_seed()),
        llm_factory=lambda _m: model,
        voice=Voice(SimulatedSTT(), tts or SimulatedTTS(), limits or Limits()),
    )


def _until(ws: Any, kind: str, limit: int = 40) -> list[Any]:
    """Messages up to and including the first of ``kind``; audio as ("audio", seconds)."""
    out: list[Any] = []
    for _ in range(limit):
        msg = ws.receive()
        if msg.get("bytes") is not None:
            out.append(("audio", AudioClip.from_wav_bytes(msg["bytes"]).duration))
            continue
        data = json.loads(msg["text"])
        out.append(data)
        if data["type"] == kind:
            return out
    raise AssertionError(f"no {kind!r} in {out}")


def _of(messages: list[Any], kind: str) -> list[dict[str, Any]]:
    return [m for m in messages if isinstance(m, dict) and m["type"] == kind]


@pytest.fixture()
def client() -> Any:
    with TestClient(create_app(_services(), console=False)) as c:
        yield c


def test_page_assets_and_info(client: Any) -> None:
    assert "<canvas" in client.get("/").text
    assert client.get("/call.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/call.css").status_code == 200
    info = client.get("/api/info").json()
    assert info["llm_scripted"] and info["stt_simulated"] and info["tts_simulated"]
    assert info["console"] is False
    assert {s["key"] for s in info["samples"]} >= {"pill_en", "visit_it"}
    assert client.get("/api/samples/pill_it.wav").headers["content-type"] == "audio/wav"
    assert client.get("/api/samples/nope.wav").status_code == 404


def test_typed_small_talk_is_answered_and_spoken(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "language": "it"}))
        ws.send_text(json.dumps({"type": "text", "text": "Buongiorno, come sta?"}))
        out = _until(ws, "done")
    robot = _of(out, "robot")[0]
    assert robot["text"].startswith("Sto bene") and robot["detail"]["kind"] == "small_talk"
    assert sum(1 for m in out if isinstance(m, tuple)) == 2  # two sentences, two pieces of audio


def test_a_spoken_clip_makes_the_same_decision_as_typing(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "sample", "key": "visit_it"}))
        out = _until(ws, "done")
        ws.send_text(json.dumps({"type": "feedback", "outcome": "accepted"}))
        notice = _until(ws, "notice")[-1]
    assert _of(out, "user")[0]["text"] == SCENARIOS[1].text_it
    detail = _of(out, "robot")[0]["detail"]
    assert detail["strategy"] == "suggest_video_call_family" and detail["chosen_by"] == "engine"
    assert all(x["id"] and x["why"] for x in detail["excluded"])
    assert "exp_" in notice["text"]


def test_pcm_from_the_browser_is_heard(client: Any) -> None:
    from contextcue.voice.stt import sample_path, samples

    clip = AudioClip.from_file(sample_path(next(s for s in samples() if s.key == "pill" and s.language == "en")))
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(clip.to_int16().tobytes())
        out = _until(ws, "done")
    assert _of(out, "robot")[0]["detail"]["strategy"] == "remind_medication"


def test_silence_and_noise_are_ignored_quietly(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(np.zeros(16_000, dtype=np.int16).tobytes())
        assert _until(ws, "ignored")[-1]["reason"] == "silence"


def test_too_long_is_said_out_loud() -> None:
    app = create_app(_services(limits=Limits(max_clip=0.5)), console=False)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_bytes((np.ones(16_000, dtype=np.int16) * 3000).tobytes())
        out = _until(ws, "done")
    assert _of(out, "robot")[0]["detail"] == {"kind": "status", "status": "too_long"}


def test_an_interruption_drops_the_rest_of_the_reply() -> None:
    slow = SlowTTS(0.4)
    app = create_app(_services(tts=slow), console=False)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": SCENARIOS[1].text}))
        _until(ws, "robot")
        ws.send_text(json.dumps({"type": "interrupt"}))
        ws.send_text(json.dumps({"type": "text", "text": "thanks"}))
        out = _until(ws, "done")
    robot = _of(out, "robot")
    assert [r["text"] for r in robot] == ["You're welcome, any time."]  # nothing more of the first reply
    time.sleep(0.5)
    assert "Would you like to call her on video, just to say hello?" not in slow.spoken


def test_the_llm_being_down_is_said_and_nothing_is_decided() -> None:
    def down(task: str, system: str, prompt: str) -> Any:
        raise LLMUnavailableError("quota", "429")

    app = create_app(_services(llm=ScriptedLLM(down)), console=False)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": "I feel lonely"}))
        out = _until(ws, "done")
    assert _of(out, "robot")[0]["detail"] == {"kind": "status", "status": "llm_unavailable"}


def test_a_failing_voice_keeps_the_reply_on_screen() -> None:
    class Broken(SimulatedTTS):
        def synthesize(self, text: str, language: str) -> AudioClip:
            raise SpeechError("tts_failed", "no voice")

    app = create_app(_services(tts=Broken()), console=False)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": "Hello"}))
        out = _until(ws, "done")
    assert _of(out, "robot")[0]["text"].startswith("Hello!")
    assert "speech output failed" in _of(out, "notice")[0]["text"]


def test_the_console_is_mounted_next_to_the_call() -> None:
    pytest.importorskip("gradio")
    with TestClient(create_app(_services(), console=True)) as c:
        assert c.get("/api/info").json()["console"] is True
        assert c.get("/console/").status_code == 200


def test_warm_up_loads_the_voice() -> None:
    loaded = threading.Event()

    class Loading(SimulatedTTS):
        def load(self) -> None:
            loaded.set()

    warm_up(_services(tts=Loading()))
    assert loaded.wait(2)
    assert describe(_services())["llm"] == "scripted-demo"


# --------------------------------------------------------------------------- Kokoro and Gemini


class FakeKokoro:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str, str]] = []

    def create(self, text: str, voice: str, speed: float = 1.0, lang: str = "en-us") -> tuple[Any, int]:
        if self.fail:
            raise RuntimeError("phonemizer exploded")
        self.calls.append((text, voice, lang))
        return np.zeros(2400, dtype=np.float32), 24_000


def test_kokoro_speaks_each_language_with_its_voice() -> None:
    fake = FakeKokoro()
    voice = KokoroTTS(model=fake)
    clip = voice.synthesize("Buongiorno!", "it")
    voice.synthesize("Hello!", "en")
    voice.synthesize("Hallo!", "de")  # unsupported: English
    assert clip.rate == 24_000 and clip.duration == pytest.approx(0.1)
    assert fake.calls == [
        ("Buongiorno!", "if_sara", "it"),
        ("Hello!", "af_heart", "en-us"),
        ("Hallo!", "af_heart", "en-us"),
    ]
    with pytest.raises(SpeechError):
        KokoroTTS(model=FakeKokoro(fail=True)).synthesize("x", "en")


def test_kokoro_without_its_model_says_how_to_get_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("kokoro_onnx")
    monkeypatch.setenv("CONTEXTCUE_KOKORO_DIR", str(tmp_path))
    assert tts_module.kokoro_dir() == tmp_path
    assert not tts_module.kokoro_ready()
    with pytest.raises(SpeechError, match="--download-voice"):
        KokoroTTS()


def test_auto_prefers_kokoro_only_when_it_is_ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import contextcue.voice as voice_module

    monkeypatch.setattr(voice_module, "_kokoro_usable", lambda: False)
    assert not isinstance(make_tts("auto"), KokoroTTS)
    monkeypatch.setattr(voice_module, "_kokoro_usable", lambda: True)
    monkeypatch.setattr(voice_module, "KokoroTTS", lambda: SimpleNamespace(name="Kokoro (local)"))
    assert make_tts("auto").name == "Kokoro (local)"  # type: ignore[union-attr]


def test_kokoro_dir_follows_the_cache_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("CONTEXTCUE_KOKORO_DIR", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert tts_module.kokoro_dir() == tmp_path / "contextcue" / "kokoro"


def _gemini_client(data: bytes | Exception) -> Any:
    def generate_content(**kwargs: Any) -> Any:
        if isinstance(data, Exception):
            raise data
        part = SimpleNamespace(inline_data=SimpleNamespace(data=data))
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


def test_gemini_voice_returns_24_khz_speech() -> None:
    pcm = (np.ones(4800, dtype=np.int16) * 1000).tobytes()
    clip = GeminiTTS(client=_gemini_client(pcm)).synthesize("Ciao", "it")
    assert clip.rate == 24_000 and clip.duration == pytest.approx(0.2)


@pytest.mark.parametrize("data", [b"", RuntimeError("quota")])
def test_gemini_voice_failures_are_speech_errors(data: Any) -> None:
    with pytest.raises(SpeechError):
        GeminiTTS(client=_gemini_client(data)).synthesize("Hi", "en")


def test_gemini_voice_needs_a_key_and_is_never_automatic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(SpeechError, match="GEMINI_API_KEY"):
        GeminiTTS()
    assert not isinstance(make_tts("auto"), GeminiTTS)


# --------------------------------------------------------------------------- the command


def test_the_command_starts_the_call_page_without_a_key(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    import uvicorn

    from contextcue.call import server

    started: dict[str, Any] = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port, log_level: started.update(app=app, port=port))
    assert server.main(["--store", "memory", "--offline-demo", "--stt", "simulated", "--tts", "simulated"]) == 0
    assert started["port"] == 7870
    out = capsys.readouterr().out
    assert "http://127.0.0.1:7870/" in out and "simulated" in out


def test_the_command_downloads_the_voice_on_request(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from contextcue.call import server

    monkeypatch.setattr(tts_module, "download_kokoro", lambda: tmp_path)
    assert server.main(["--download-voice"]) == 0


# --------------------------------------------------------------------------- what the review found


def _situations(task: str, system: str, prompt: str) -> Any:
    """An LLM that reads two situations, and gives bad answers to choose and narrate (the engine decides)."""
    if task == "extract":
        if "gardening" in prompt.rsplit('"""', 2)[-2]:
            return {
                "event_type": "user_declines_activity",
                "target_activity": "gardening",
                "declined_activities": ["gardening"],
                "appraisal": {},
                "reading": "The user does not want to garden.",
            }
        return {"event_type": "user_expresses_boredom", "user_emotion": "sadness", "appraisal": {}, "reading": "bored"}
    return "not json"


def test_a_decline_holds_for_the_rest_of_the_call() -> None:
    app = create_app(_services(llm=ScriptedLLM(_situations)), console=False)
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": "No gardening for me today"}))
        _until(ws, "done")
        ws.send_text(json.dumps({"type": "text", "text": "I'm so bored"}))
        detail = _of(_until(ws, "done"), "robot")[0]["detail"]
    assert detail["event"] == "user_expresses_boredom"
    assert "suggest_gardening" in {x["id"] for x in detail["excluded"]}
    assert detail["strategy"] != "suggest_gardening"
    # a new call starts clean
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": "I'm so bored"}))
        detail = _of(_until(ws, "done"), "robot")[0]["detail"]
    assert "suggest_gardening" not in {x["id"] for x in detail["excluded"]}


def test_offline_an_unknown_sentence_is_said_to_be_outside_the_script(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "text", "text": "I fell down in the kitchen"}))
        out = _until(ws, "done")
    robot = _of(out, "robot")[0]
    assert robot["detail"] == {"kind": "status", "status": "out_of_script"}
    assert "offline demo" in robot["text"]


@pytest.mark.parametrize(
    ("text", "small"),
    [
        ("Hello", True),
        ("Buongiorno, come sta?", True),
        ("thank you so much", True),
        ("How do I take my pill?", False),
        ("I fell down in the kitchen", False),
        ("Hi, my daughter called and she cannot come on Sunday anymore", False),
    ],
)
def test_the_offline_demo_only_takes_real_small_talk_as_small_talk(text: str, small: bool) -> None:
    from contextcue.agent.demo import is_small_talk

    assert is_small_talk(text) is small


def test_another_web_page_cannot_open_the_call(client: Any) -> None:
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws", headers={"origin": "http://evil.example"}):
        pass
    with client.websocket_connect("/ws", headers={"origin": "http://testserver"}) as ws:
        ws.send_text(json.dumps({"type": "text", "text": "Hello"}))
        assert _of(_until(ws, "done"), "robot")


def test_the_page_is_told_when_words_leave_the_computer() -> None:
    assert describe(_services())["llm_hosted"] is False
    hosted = ScriptedLLM(lambda *a: {}, name="gemini-3.5-flash-lite")
    assert describe(_services(llm=hosted))["llm_hosted"] is True
    assert describe(_services(llm=hosted))["model"] is None  # a model name, not a choice in the settings


# --------------------------------------------------------------------------- settings


def test_settings_change_the_robot_for_this_call_only(client: Any) -> None:
    info = client.get("/api/info").json()
    assert {"low_battery", "available"} <= {s["id"] for s in info["states"]}
    assert [p["id"] for p in info["presets"]] == ["graph", "nature", "social", "calm_indoors"]
    assert info["graph_states"] == ["available"]
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "settings", "states": ["low_battery"], "preset": "nature"}))
        reply = _until(ws, "settings")[-1]
        assert (reply["type"], reply["states"], reply["preset"]) == ("settings", ["low_battery"], "nature")
        ws.send_text(json.dumps({"type": "sample", "key": "gardening_en"}))
        detail = _of(_until(ws, "done"), "robot")[0]["detail"]
        assert {"suggest_walk", "suggest_gardening"} <= {x["id"] for x in detail["excluded"]}  # low battery holds
        ws.send_text(json.dumps({"type": "settings", "states": ["no_such_state"], "preset": "nope"}))
        assert _until(ws, "settings")[-1]["states"] == ["low_battery"]  # unknown values change nothing
        ws.send_text(json.dumps({"type": "settings", "states": None}))
        assert _until(ws, "settings")[-1]["states"] == ["available"]  # back to the graph
    assert client.get("/api/info").json()["graph_states"] == ["available"]  # the graph never changed


def test_a_call_can_switch_its_model_to_one_the_page_offers(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude" if name == "claude" else None)
    info = client.get("/api/info").json()
    assert info["llm_scripted"] is True and info["llm_hosted"] is False
    offered = {p["id"]: p for p in info["providers"]}
    assert offered["demo"]["available"] and offered["claude"]["available"] and offered["claude"]["hosted"]
    assert offered["claude"]["models"] == ["haiku", "sonnet", "opus"]
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "settings", "states": None, "model": "claude:haiku"}))
        reply = _until(ws, "settings")[-1]
        assert (reply["model"], reply["llm_scripted"], reply["llm_hosted"]) == ("claude:haiku", False, True)
        for refused in ("claude:--help", "claude:/bin/sh", "gemini:x", "nope", 7):  # not offered: nothing changes
            ws.send_text(json.dumps({"type": "settings", "states": None, "model": refused}))
            assert _until(ws, "settings")[-1]["model"] == "claude:haiku"
        ws.send_text(json.dumps({"type": "settings", "states": None, "model": "demo"}))
        reply = _until(ws, "settings")[-1]
        assert (reply["model"], reply["llm_scripted"], reply["llm_hosted"]) == ("demo", True, False)
        ws.send_text(json.dumps({"type": "sample", "key": "pill_en"}))
        assert _of(_until(ws, "done"), "robot")[0]["detail"]["kind"] == "decision"  # the demo answers again


def test_each_sentence_is_named_before_its_audio_and_the_turn_is_timed(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "language": "it"}))
        ws.send_text(json.dumps({"type": "text", "text": "Buongiorno, come sta?"}))
        out = _until(ws, "done")
    robot = _of(out, "robot")[0]
    sentences = _of(out, "sentence")
    assert [s["index"] for s in sentences] == [0, 1]
    assert " ".join(s["text"] for s in sentences) == robot["text"]
    for s in sentences:  # the audio for a sentence follows its text
        assert isinstance(out[out.index(s) + 1], tuple)
    timing = _of(out, "timing")
    assert len(timing) == 1 and out.index(timing[0]) > out.index(sentences[0]) + 1
    assert timing[0]["hear_ms"] is None  # typed: nothing to hear
    assert all(isinstance(timing[0][k], int) for k in ("think_ms", "voice_ms", "total_ms"))


def test_a_decision_names_the_robots_feeling_in_the_page_language(client: Any) -> None:
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "language": "it"}))
        ws.send_text(json.dumps({"type": "sample", "key": "pill_it"}))
        detail = _of(_until(ws, "done"), "robot")[0]["detail"]
    assert detail["kind"] == "decision" and detail["robot_emotion"]
    assert detail["robot_emotion_label"] and detail["robot_emotion_label"] != "-"
