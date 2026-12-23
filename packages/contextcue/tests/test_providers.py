"""The language model choices: the Claude Code and Claude API clients, and the providers a page may offer."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from contextcue.agent.llm import AnthropicClient, ClaudeCodeClient, LLMUnavailableError
from contextcue.agent.providers import allowed, default_spec, describe_spec, is_spec, make_llm, parse_spec, providers

# --------------------------------------------------------------------------- the claude command


class FakeRun:
    """Stands in for subprocess.run and remembers how it was called."""

    def __init__(self, stdout: str = "", stderr: str = "", error: BaseException | None = None) -> None:
        self.stdout, self.stderr, self.error = stdout, stderr, error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, args: list[str], **kw: Any) -> Any:
        self.calls.append({"args": args, **kw, "cwd_existed": Path(kw["cwd"]).is_dir()})
        if self.error is not None:
            raise self.error
        return SimpleNamespace(stdout=self.stdout, stderr=self.stderr, returncode=0)


def _answer(result: str, **extra: Any) -> str:
    return json.dumps({"type": "result", "is_error": False, "result": result, **extra})


def test_claude_code_runs_the_command_with_nothing_but_the_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-passed")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-should-not-be-passed")
    run = FakeRun(_answer('{"ok": true}'))
    client = ClaudeCodeClient("haiku", cli="/opt/claude", runner=run)
    assert client.name == "claude-code:haiku"
    assert client.generate("extract", "SYSTEM", "PROMPT", json_mode=True) == '{"ok": true}'
    call = run.calls[0]
    args = call["args"]
    assert args[:2] == ["/opt/claude", "-p"]
    assert args[args.index("--model") + 1] == "haiku"
    assert args[args.index("--system-prompt") + 1] == "SYSTEM"
    assert args[args.index("--tools") + 1] == ""  # no tools
    assert args[args.index("--setting-sources") + 1] == ""  # no settings, hooks or CLAUDE.md
    assert {"--no-session-persistence", "--strict-mcp-config"} <= set(args)
    assert args[args.index("--effort") + 1] == "low"
    assert "--bare" not in args  # it would skip the login
    assert call["input"] == "PROMPT"  # the prompt goes on stdin, not in the arguments
    assert "ANTHROPIC_API_KEY" not in call["env"] and "ANTHROPIC_AUTH_TOKEN" not in call["env"]
    assert call["cwd_existed"] and not Path(call["cwd"]).exists()  # an empty folder, removed afterwards


@pytest.mark.parametrize(
    ("run", "kind"),
    [
        (FakeRun(json.dumps({"is_error": True, "result": "You've hit your limit", "api_error_status": 429})), "quota"),
        (FakeRun(json.dumps({"is_error": True, "result": "Overloaded", "api_error_status": 529})), "busy"),
        (FakeRun("not json", stderr="boom"), "busy"),
        (FakeRun(error=subprocess.TimeoutExpired("claude", 90)), "busy"),
        (FakeRun(error=FileNotFoundError("claude")), "busy"),
    ],
)
def test_claude_code_failures_are_reported_as_unavailable(run: FakeRun, kind: str) -> None:
    client = ClaudeCodeClient("sonnet", cli="/opt/claude", runner=run)
    with pytest.raises(LLMUnavailableError) as err:
        client.generate("narrate", "s", "p", json_mode=False)
    assert err.value.kind == kind


def test_claude_code_needs_the_command(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="claude command"):
        ClaudeCodeClient("haiku")


# --------------------------------------------------------------------------- the Claude API


class FakeStatusError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status_code = status


class FakeMessages:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text="Hello")]
        return SimpleNamespace(content=blocks, stop_reason="end_turn")


def _sdk(error: Exception | None = None) -> Any:
    plain, beta = FakeMessages(error), FakeMessages(error)
    return SimpleNamespace(messages=plain, beta=SimpleNamespace(messages=beta))


def test_claude_api_sends_effort_and_a_fallback_and_reads_the_text() -> None:
    sdk = _sdk()
    client = AnthropicClient("claude-opus-5-5", client=sdk)
    assert client.generate("narrate", "SYSTEM", "PROMPT", json_mode=False) == "Hello"
    sent = sdk.beta.messages.kwargs
    assert sent["model"] == "claude-opus-5-5" and sent["system"] == "SYSTEM"
    assert sent["messages"] == [{"role": "user", "content": "PROMPT"}]
    assert sent["output_config"] == {"effort": "low"}
    assert sent["fallbacks"] == "default" and sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert "temperature" not in sent  # current models reject it


def test_claude_api_haiku_has_no_fallback() -> None:
    sdk = _sdk()
    assert AnthropicClient("claude-haiku-5-5", client=sdk).generate("x", "s", "p", json_mode=True) == "Hello"
    assert sdk.messages.kwargs["model"] == "claude-haiku-5-5" and "fallbacks" not in sdk.messages.kwargs


@pytest.mark.parametrize(("status", "kind"), [(429, "quota"), (529, "busy"), (None, "busy")])
def test_claude_api_errors_worth_a_fallback(status: int | None, kind: str) -> None:
    error: Exception = FakeStatusError(status) if status else ConnectionError("offline")
    with pytest.raises(LLMUnavailableError) as err:
        AnthropicClient("claude-haiku-5-5", client=_sdk(error)).generate("x", "s", "p", json_mode=True)
    assert err.value.kind == kind


def test_claude_api_request_errors_go_through() -> None:
    with pytest.raises(FakeStatusError):
        AnthropicClient("claude-haiku-5-5", client=_sdk(FakeStatusError(400))).generate("x", "s", "p", json_mode=True)


# --------------------------------------------------------------------------- the providers a page offers


def _offered(env: dict[str, str], claude: bool, tmp_path: Path, sdk: bool = True) -> dict[str, Any]:
    found = providers(
        env, which=lambda n: "/usr/bin/claude" if claude else None, home=tmp_path, installed=lambda m: sdk
    )
    return {p.id: p for p in found}


def test_providers_follow_what_this_computer_has(tmp_path: Path) -> None:
    none = _offered({}, claude=False, tmp_path=tmp_path)
    assert [p for p, x in none.items() if x.available] == ["demo"]
    assert none["claude"].needs and none["anthropic"].needs and none["gemini"].needs == "set GEMINI_API_KEY"
    assert not none["demo"].hosted and none["claude"].hosted and not none["ollama"].hosted

    env = {"GEMINI_API_KEY": "k", "GROQ_API_KEY": "k", "CONTEXTCUE_OLLAMA_MODEL": "qwen3:8b"}
    some = _offered(env, claude=True, tmp_path=tmp_path)
    assert {p for p, x in some.items() if x.available} == {"demo", "claude", "gemini", "groq", "ollama"}
    assert some["ollama"].models == ("qwen3:8b",)
    assert some["claude"].as_dict()["models"] == ["haiku", "sonnet", "opus"]


def test_the_claude_api_needs_its_extra_and_a_credential(tmp_path: Path) -> None:
    assert not _offered({"ANTHROPIC_API_KEY": "k"}, False, tmp_path, sdk=False)["anthropic"].available
    assert "pip install" in _offered({}, False, tmp_path, sdk=False)["anthropic"].needs
    assert _offered({"ANTHROPIC_API_KEY": "k"}, False, tmp_path)["anthropic"].available
    assert not _offered({}, False, tmp_path)["anthropic"].available
    (tmp_path / ".config" / "anthropic").mkdir(parents=True)  # a profile from `ant auth login`
    assert _offered({}, False, tmp_path)["anthropic"].available


def test_specs() -> None:
    assert parse_spec("claude:haiku") == ("claude", "haiku")
    assert parse_spec("openrouter:openai/gpt-oss-20b:free") == ("openrouter", "openai/gpt-oss-20b:free")
    assert parse_spec("demo") == ("demo", "scripted")
    for not_a_spec in (None, "", "gemini-3.5-flash-lite", "claude:", "evil:x"):
        assert not is_spec(not_a_spec)
    assert describe_spec("claude:opus") == {"model": "claude:opus", "scripted": False, "hosted": True}
    assert describe_spec("demo")["scripted"] and not describe_spec("ollama:qwen3:8b")["hosted"]
    assert describe_spec("gemini-x") == {"model": "gemini-x", "scripted": False, "hosted": False}


def test_only_offered_models_are_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
    assert allowed("claude:sonnet", {}) and allowed("demo", {})
    assert not allowed("claude:--help", {}) and not allowed("gemini:x", {}) and not allowed("x", {})
    assert default_spec("claude", {}) == "claude:haiku" and default_spec("demo", {}) == "demo"


def test_make_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)  # a key in the developer's shell must not leak in
    assert make_llm("demo").name == "scripted-demo"
    assert make_llm("claude:opus").name == "claude-code:opus"
    assert make_llm("ollama:qwen3:8b", {}).name == "ollama:qwen3:8b"
    with pytest.raises(ValueError, match="not a model spec"):
        make_llm("gpt")
    with pytest.raises(ValueError, match="no Gemini API key"):
        make_llm("gemini:gemini-x", {})


def test_services_build_a_model_from_a_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numpy", reason="the interface needs the [ui] extra")
    from contextcue.ui.app import make_services

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
    demo = make_services("memory", offline_demo=True)
    assert demo.default_model == "demo" and demo.llm("demo") is demo.llm("demo")
    assert getattr(demo.llm("claude:sonnet"), "name", None) == "claude-code:sonnet"  # a call may pick another model
    assert demo.llm("claude:--help") is demo.llm("demo")  # not offered: the default instead
    claude = make_services("memory", "sonnet", llm="claude")
    assert claude.default_model == "claude:sonnet" and getattr(claude.llm(None), "name", None) == "claude-code:sonnet"
    assert make_services("memory", llm="claude").default_model == "claude:haiku"
    assert make_services("memory", llm="claude:opus").default_model == "claude:opus"


# --------------------------------------------------------------------------- claude processes kept warm


class FakeProc:
    """Stands in for a claude process started ahead of time."""

    def __init__(self, args: list[str], out: str = "", dead: bool = False, **kw: Any) -> None:
        self.args, self.kw, self.out = args, kw, out
        self.sent: list[str] = []
        self.killed = dead

    def poll(self) -> int | None:
        return 0 if self.killed else None

    def communicate(self, message: str, timeout: float) -> tuple[str, str]:
        self.sent.append(message)
        if self.out == "timeout":
            raise subprocess.TimeoutExpired("claude", timeout)
        return self.out, ""

    def kill(self) -> None:
        self.killed = True

    def wait(self, timeout: float) -> int:
        return 0


class FakeSpawner:
    def __init__(self, out: str = "", dead: bool = False) -> None:
        self.out, self.dead = out, dead
        self.procs: list[FakeProc] = []

    def __call__(self, args: list[str], **kw: Any) -> FakeProc:
        proc = FakeProc(args, self.out, self.dead, **kw)
        self.procs.append(proc)
        return proc


def _stream(result: str) -> str:
    return "\n".join([json.dumps({"type": "system", "subtype": "init"}), _answer(result)]) + "\n"


def _warm(spawner: FakeSpawner, run: FakeRun | None = None, **kw: Any) -> ClaudeCodeClient:
    client = ClaudeCodeClient(
        "haiku", cli="/opt/claude", runner=run or FakeRun(_answer("cold")), spawner=spawner, prewarm=False, **kw
    )
    assert client._pool is not None
    client._pool.background = False  # fill in this thread, so the test sees every process
    client._pool.fill()
    return client


def test_a_warm_process_answers_once_and_is_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-passed")
    spawner = FakeSpawner(_stream('{"ok": true}'))
    run = FakeRun(_answer("cold"))
    client = _warm(spawner, run, warm=2)
    started = len(spawner.procs)
    assert started == 2
    assert client.generate("extract", "STEP RULES", "PROMPT", json_mode=True) == '{"ok": true}'
    assert run.calls == []  # no cold start
    used = next(p for p in spawner.procs if p.sent)
    message = json.loads(used.sent[0])
    assert message["type"] == "user" and message["message"]["content"].startswith("STEP RULES")
    assert message["message"]["content"].endswith("PROMPT")
    args = used.args
    assert args[args.index("--input-format") + 1] == "stream-json" and args[args.index("--tools") + 1] == ""
    assert args[args.index("--setting-sources") + 1] == "" and "--no-session-persistence" in args
    assert "ANTHROPIC_API_KEY" not in used.kw["env"]
    assert len([p for p in spawner.procs if p.sent]) == 1  # one message per process, never a second
    assert len(spawner.procs) == 3  # the used one was replaced
    client.close()
    assert all(p.killed for p in spawner.procs if not p.sent)


def test_a_dead_or_silent_warm_process_falls_back_to_a_cold_start() -> None:
    for spawner in (FakeSpawner(dead=True), FakeSpawner("no result here\n")):
        run = FakeRun(_answer("cold"))
        client = _warm(spawner, run, warm=1)
        assert client.generate("chat", "s", "p", json_mode=False) == "cold"
        assert len(run.calls) == 1
        client.close()


def test_old_warm_processes_are_ended_unused() -> None:
    spawner = FakeSpawner(_stream("warm"))
    run = FakeRun(_answer("cold"))
    client = _warm(spawner, run, warm=1, max_age=0.0)
    assert client.generate("chat", "s", "p", json_mode=False) == "cold"
    assert spawner.procs[0].killed and spawner.procs[0].sent == []
    client.close()


def test_a_warm_process_that_hangs_is_busy_not_retried() -> None:
    run = FakeRun(_answer("cold"))
    client = _warm(FakeSpawner("timeout"), run, warm=1)
    with pytest.raises(LLMUnavailableError) as err:
        client.generate("chat", "s", "p", json_mode=False)
    assert err.value.kind == "busy" and run.calls == []
    client.close()


def test_warm_errors_are_reported_like_cold_ones() -> None:
    out = json.dumps({"type": "result", "is_error": True, "result": "You've hit your limit", "api_error_status": 429})
    client = _warm(FakeSpawner(out + "\n"), warm=1)
    with pytest.raises(LLMUnavailableError) as err:
        client.generate("chat", "s", "p", json_mode=False)
    assert err.value.kind == "quota"
    client.close()


def test_the_warm_count_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextcue.agent import providers as prov

    made: list[int] = []
    monkeypatch.setattr(prov, "ClaudeCodeClient", lambda model, warm: made.append(warm) or model)
    for value, expected in (("0", 0), ("3", 3), ("99", 4), ("x", 2), ("", 2)):
        make_llm("claude:haiku", {"CONTEXTCUE_CLAUDE_WARM": value})
        assert made[-1] == expected
    make_llm("claude:haiku", {})
    assert made[-1] == 2


def test_the_default_model_has_one_client(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numpy", reason="the interface needs the [ui] extra")
    from contextcue.ui.app import make_services

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/claude")
    services = make_services("memory", llm="claude:opus")
    assert services.llm_factory is not None
    assert services.llm("claude:opus") is services.llm_factory(None)  # not a second client with its own processes


def test_an_unused_model_stops_renewing_its_processes() -> None:
    spawner = FakeSpawner(_stream("warm"))
    client = _warm(spawner, warm=2, max_age=0.0)  # every process is already too old
    pool = client._pool
    assert pool is not None
    started = len(spawner.procs)
    pool.last_used -= pool.idle + 1  # nobody asked for ten minutes
    pool.fill()
    assert pool._ready == [] and len(spawner.procs) == started  # the old ones ended, no new ones
    assert all(p.killed for p in spawner.procs)
    client.prewarm()  # picked again in a call: processes start at once
    assert len(spawner.procs) == started + 2
    client.close()
