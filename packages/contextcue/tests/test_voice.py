"""Voice: the bundled clips, the providers, and one full turn through the same chat path as typing."""

from __future__ import annotations

import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy", reason="the voice tests need the [ui] or [voice] extra")

import numpy as np

from contextcue import Engine, MemoryStore
from contextcue.agent import LLMUnavailableError
from contextcue.agent.demo import scripted_llm
from contextcue.ui.session import (
    Services,
    cancel_voice,
    chat_turn,
    new_session,
    record_feedback,
    voice_chat_turn,
)
from contextcue.voice import (
    AudioClip,
    Limits,
    SimulatedSTT,
    SimulatedTTS,
    SpeechError,
    Transcript,
    Voice,
    VoiceStatus,
    is_silent,
    make_stt,
    make_tts,
    message,
    voice_turn,
)
from contextcue.voice.stt import sample_path, samples
from contextcue.voice.turn import MESSAGES

SPOKEN = [s for s in samples() if s.text]


def _clip(name: str) -> AudioClip:
    return AudioClip.from_file(sample_path(next(s for s in samples() if s.file == name)))


@pytest.fixture(scope="module")
def stt() -> SimulatedSTT:
    return SimulatedSTT()


def _services(voice: Voice | None = None, llm: Any = None) -> Services:
    llm = llm or scripted_llm()
    return Services(
        engine=Engine(MemoryStore.from_seed()),
        llm_factory=lambda model: llm,
        default_model="m",
        voice=voice or Voice(SimulatedSTT(), SimulatedTTS(), Limits()),
    )


# --------------------------------------------------------------------------- audio and providers


def test_bundled_clips_exist_in_both_languages() -> None:
    langs = {(s.key, s.language) for s in SPOKEN}
    assert langs == {(k, lang) for k in ("pill", "visit", "gardening") for lang in ("en", "it")}
    for s in samples():
        clip = AudioClip.from_file(sample_path(s))
        assert clip.rate == 16_000 and 1.5 < clip.duration < 8


def test_silence_is_detected() -> None:
    assert is_silent(_clip("silence.wav"))
    assert not is_silent(_clip("pill_en.wav"))
    assert is_silent(AudioClip.from_array(16_000, np.zeros(0, dtype=np.int16)))


def test_wav_round_trip_and_resampling() -> None:
    clip = _clip("visit_en.wav")
    again = AudioClip.from_wav_bytes(clip.to_wav_bytes())
    assert again.rate == clip.rate and len(again.samples) == len(clip.samples)
    up = clip.resample(44_100)
    assert abs(up.duration - clip.duration) < 0.01
    stereo = AudioClip.from_array(8_000, np.stack([clip.to_int16()[:800]] * 2, axis=1))
    assert stereo.samples.ndim == 1 and stereo.rate == 8_000


@pytest.mark.parametrize("sample", SPOKEN, ids=lambda s: s.file)
def test_simulated_recogniser_knows_each_clip(stt: SimulatedSTT, sample: Any) -> None:
    got = stt.transcribe(AudioClip.from_file(sample_path(sample)))
    assert got.text == sample.text and got.language == sample.language and got.simulated


def test_simulated_recogniser_survives_re_encoding(stt: SimulatedSTT) -> None:
    # What a browser upload does: another rate, a little noise, a different amplitude.
    clip = _clip("gardening_it.wav").resample(48_000)
    rng = np.random.default_rng(0)
    noisy = AudioClip((clip.samples * 0.7 + rng.normal(0, 0.002, len(clip.samples))).astype(np.float32), 48_000)
    assert stt.transcribe(noisy).text == next(s.text for s in SPOKEN if s.file == "gardening_it.wav")


def test_simulated_recogniser_refuses_other_audio(stt: SimulatedSTT) -> None:
    t = np.arange(16_000 * 3) / 16_000
    tone = AudioClip((0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), 16_000)
    with pytest.raises(SpeechError) as info:
        stt.transcribe(tone)
    assert info.value.kind == "unrecognised"


def test_simulated_tts_is_short_and_labelled() -> None:
    tts = SimulatedTTS()
    clip = tts.synthesize("Hello there, how are you today?", "en")
    assert tts.simulated and 0.3 <= clip.duration <= 1.5 and not is_silent(clip)


def test_provider_choice() -> None:
    assert make_stt("off") is None and make_tts("off") is None
    assert isinstance(make_stt("simulated"), SimulatedSTT)
    assert isinstance(make_tts("simulated"), SimulatedTTS)
    with pytest.raises(ValueError):
        make_stt("cloud")


@pytest.mark.skipif(shutil.which("say") is None, reason="macOS 'say' not available")
def test_say_speaks_both_languages_and_leaves_no_file() -> None:
    from contextcue.voice import SayTTS

    before = set(Path(tempfile.gettempdir()).glob("contextcue-tts-*"))
    tts = SayTTS()
    for lang, text in (("en", "Hello."), ("it", "Ciao.")):
        clip = tts.synthesize(text, lang)
        assert clip.duration > 0.2 and not is_silent(clip)
    assert set(Path(tempfile.gettempdir()).glob("contextcue-tts-*")) == before


def _whisper_ready() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    os.environ.setdefault("HF_HUB_OFFLINE", "1")  # never download in tests
    try:
        from contextcue.voice import WhisperSTT

        WhisperSTT()._load()
    except Exception:
        return False
    return True


@pytest.mark.skipif(not _whisper_ready(), reason="faster-whisper or its cached 'base' model is not available")
@pytest.mark.parametrize("name", ["pill_en.wav", "visit_it.wav", "gardening_it.wav"])
def test_local_whisper_gives_the_same_decision_as_the_script(name: str) -> None:
    from contextcue.voice import WhisperSTT

    services = _services(Voice(WhisperSTT(), None, Limits()))
    result = voice_chat_turn(services, new_session(services), _clip(name))
    expected = next(s for s in SPOKEN if s.file == name)
    typed = chat_turn(services, new_session(services), expected.text)
    assert result.status == VoiceStatus.OK and result.language == expected.language
    assert result.turn.strategy.id == typed.strategy.id


# --------------------------------------------------------------------------- one full turn


@pytest.mark.parametrize("name", ["pill_en.wav", "pill_it.wav", "visit_en.wav", "gardening_it.wav"])
def test_voice_turn_is_the_typed_turn(name: str) -> None:
    services = _services()
    session = new_session(services)
    result = voice_chat_turn(services, session, _clip(name))
    expected = next(s for s in SPOKEN if s.file == name)
    assert result.status == VoiceStatus.OK
    assert result.transcript is not None and result.transcript.text == expected.text
    typed = chat_turn(services, new_session(services), expected.text)
    # Same decision, same choice, same reply: voice adds no second path.
    assert result.turn.decision.to_json() == typed.decision.to_json()
    assert result.turn.strategy.id == typed.strategy.id and result.reply_text == typed.reply
    assert result.reply_audio is not None and result.reply_audio.duration > 0
    assert session.last_turn is result.turn and session.last_from_voice


def test_italian_speech_gets_an_italian_reply_on_an_english_page() -> None:
    services = _services()
    session = new_session(services)
    assert session.config.language == "English"
    result = voice_chat_turn(services, session, _clip("visit_it.wav"))
    assert result.language == "it" and result.reply_text.startswith("Mi dispiace")


def test_feedback_after_voice_does_not_store_what_was_said() -> None:
    services = _services()
    session = new_session(services)
    result = voice_chat_turn(services, session, _clip("pill_en.wav"))
    assert result.ok
    record_feedback(services, session, "accepted", "positive", "en")
    stored = _experience_descriptions(services)
    assert result.transcript is not None and not any(result.transcript.text in d for d in stored)

    services, session = _services(), None
    session = new_session(services)
    session.keep_transcripts = True
    result = voice_chat_turn(services, session, _clip("pill_en.wav"))
    record_feedback(services, session, "accepted", "positive", "en")
    assert any(result.transcript.text in d for d in _experience_descriptions(services))


def _experience_descriptions(services: Services) -> list[str]:
    store = services.engine.store
    assert isinstance(store, MemoryStore)
    return [str(n.properties.get("description", "")) for n in store.document().nodes if n.label == "Experience"]


# --------------------------------------------------------------------------- failures


class _SlowSTT:
    name = "slow"
    simulated = True

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds

    def transcribe(self, clip: AudioClip, language: str | None = None) -> Transcript:
        time.sleep(self.seconds)
        return Transcript("hello", "en", self.name, True)


class _BrokenSTT:
    name = "broken"
    simulated = True

    def transcribe(self, clip: AudioClip, language: str | None = None) -> Transcript:
        raise RuntimeError("model crashed")


class _BrokenTTS:
    name = "broken-tts"
    simulated = True

    def synthesize(self, text: str, language: str) -> AudioClip:
        raise SpeechError("tts_failed", "no voice")


def _never(text: str) -> Any:
    pytest.fail("the engine must not run")


def test_no_audio_silence_and_too_long_stop_before_recognition(stt: SimulatedSTT) -> None:
    tts = SimulatedTTS()
    assert voice_turn(None, stt, tts, _never).status == VoiceStatus.NO_AUDIO
    empty = AudioClip(np.zeros(0, dtype=np.float32), 16_000)
    assert voice_turn(empty, stt, tts, _never).status == VoiceStatus.NO_AUDIO
    silent = voice_turn(_clip("silence.wav"), stt, tts, _never, language="it")
    assert silent.status == VoiceStatus.SILENCE and silent.reply_text == MESSAGES["it"][VoiceStatus.SILENCE]
    assert silent.reply_audio is not None  # the robot says it did not hear
    long = voice_turn(_clip("pill_en.wav"), stt, tts, _never, limits=Limits(max_clip=1.0))
    assert long.status == VoiceStatus.TOO_LONG


def test_recognition_timeout() -> None:
    result = voice_turn(_clip("pill_en.wav"), _SlowSTT(2.0), None, _never, limits=Limits(transcribe=0.2))
    assert result.status == VoiceStatus.TIMEOUT and "transcribe" in result.detail


def test_cancel_during_recognition() -> None:
    cancel = threading.Event()
    threading.Timer(0.15, cancel.set).start()
    t0 = time.monotonic()
    result = voice_turn(_clip("pill_en.wav"), _SlowSTT(2.0), SimulatedTTS(), _never, cancel=cancel)
    assert result.status == VoiceStatus.CANCELLED and time.monotonic() - t0 < 1.0
    assert result.reply_audio is None  # a cancelled turn stays quiet


def test_cancel_from_the_session_while_a_turn_runs() -> None:
    services = _services(Voice(_SlowSTT(2.0), None, Limits()))
    session = new_session(services)
    assert cancel_voice(services, session) is False  # nothing running
    threading.Timer(0.15, lambda: cancel_voice(services, session)).start()
    result = voice_chat_turn(services, session, _clip("pill_en.wav"))
    assert result.status == VoiceStatus.CANCELLED and session.last_turn is None


def test_provider_failures_are_reported_not_raised(stt: SimulatedSTT) -> None:
    broken = voice_turn(_clip("pill_en.wav"), _BrokenSTT(), None, _never)
    assert broken.status == VoiceStatus.STT_FAILED and "model crashed" in broken.detail

    def boom(text: str) -> Any:
        raise RuntimeError("bug")

    assert voice_turn(_clip("pill_en.wav"), stt, None, boom).status == VoiceStatus.ERROR


def test_speech_output_failure_keeps_the_decision(stt: SimulatedSTT) -> None:
    services = _services(Voice(stt, _BrokenTTS(), Limits()))
    result = voice_chat_turn(services, new_session(services), _clip("pill_en.wav"))
    assert result.ok and result.reply_audio is None and "speech failed" in result.detail
    assert result.turn.strategy.id == "remind_medication"


def test_every_llm_down_gives_a_spoken_message_and_no_decision(stt: SimulatedSTT) -> None:
    class Down:
        name = "down"

        def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
            raise LLMUnavailableError("busy", "every provider is down")

    services = _services(llm=Down())
    session = new_session(services)
    result = voice_chat_turn(services, session, _clip("visit_en.wav"))
    assert result.status == VoiceStatus.LLM_UNAVAILABLE and result.turn is None
    assert result.reply_text == message(VoiceStatus.LLM_UNAVAILABLE, "en") and result.reply_audio is not None
    assert session.last_turn is None


def test_messages_exist_in_both_languages() -> None:
    assert set(MESSAGES["en"]) == set(MESSAGES["it"]) == set(VoiceStatus) - {VoiceStatus.OK}
