"""LLM clients for the agent layer.

The agent talks to a language model through the small :class:`LLMClient`
protocol, so the provider can change without touching the pipeline. Two clients
ship here:

- :class:`GeminiClient`, the provider used in the reference paper (Gemini through
  the ``google-genai`` SDK, installed with the ``[llm]`` extra);
- :class:`ScriptedLLM`, which answers from a Python function. Tests and the
  offline demo use it, so nothing in the test suite needs a network or a key.

Every answer the pipeline relies on is JSON, parsed and validated with pydantic.
A malformed answer gets one retry with the validation error in the prompt; a
second failure raises :class:`LLMOutputError`, and each step decides its own
fallback.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ValidationError

#: Model used when ``CONTEXTCUE_GEMINI_MODEL`` is not set.
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

T = TypeVar("T", bound=BaseModel)


class LLMOutputError(RuntimeError):
    """The model did not return valid JSON for the expected schema, even after a retry."""


class LLMUnavailableError(RuntimeError):
    """The provider could not answer, even after waiting and retrying.

    ``kind`` is ``"busy"`` when the model is overloaded or the service failed
    (HTTP 500, 503, 504) and ``"quota"`` when the key hit its rate or daily limit
    (HTTP 429).
    """

    def __init__(self, kind: str, detail: str) -> None:
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


#: HTTP codes worth retrying, and what they mean for the user.
RETRYABLE = {429: "quota", 500: "busy", 503: "busy", 504: "busy"}
#: Seconds to wait before each retry.
RETRY_DELAYS = (2.0, 5.0, 10.0)


def call_with_retries(
    fn: Callable[[], str],
    delays: Sequence[float] = RETRY_DELAYS,
    sleep: Callable[[float], None] | None = None,
) -> str:
    """Call ``fn``; on a retryable provider error wait and try again, up to ``len(delays)`` more times.

    Errors are recognised by their ``code`` attribute (as in ``google.genai.errors.APIError``).
    Other errors go through unchanged.
    """
    wait = sleep or time.sleep
    for attempt in range(len(delays) + 1):
        try:
            return fn()
        except Exception as err:
            code = getattr(err, "code", None)
            if code not in RETRYABLE:
                raise
            if attempt == len(delays):
                raise LLMUnavailableError(RETRYABLE[code], str(err)) from err
            wait(delays[attempt])
    raise AssertionError("unreachable")  # pragma: no cover


@runtime_checkable
class LLMClient(Protocol):
    """A text-in, text-out language model.

    ``task`` names the pipeline step (``extract``, ``select``, ``narrate``,
    ``judge``). Real clients may ignore it; scripted clients use it to answer.
    """

    name: str

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str: ...


@dataclass
class LLMCall:
    """One exchange with the model, kept for the trace."""

    task: str
    prompt: str
    response: str
    attempt: int
    provider: str = ""


@dataclass
class CallLog:
    """Every LLM exchange of one agent turn, in order."""

    calls: list[LLMCall] = field(default_factory=list)


def _strip_thinking(text: str) -> str:
    """Remove the reasoning block that thinking models (Qwen3, DeepSeek-R1 on Ollama) put before the answer."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def _strip_fences(text: str) -> str:
    """Remove a reasoning block and a Markdown code fence around a JSON answer, if the model added them."""
    text = _strip_thinking(text)
    match = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    return match.group(1).strip() if match else text.strip()


def _provider(llm: LLMClient) -> str:
    """Which model answered the last call: the fallback chain says, a single client is itself."""
    return str(getattr(llm, "last_provider", "") or llm.name)


def ask_json(
    llm: LLMClient,
    task: str,
    system: str,
    prompt: str,
    model: type[T],
    log: CallLog | None = None,
    check: Callable[[T], list[str]] | None = None,
) -> T:
    """Ask ``llm`` for JSON matching ``model``; retry once with the error if it does not.

    ``check`` adds domain rules the schema cannot express (such as "the id must be
    one of these"): it returns the problems it found, and any problem counts as an
    invalid answer.
    """
    schema = json.dumps(model.model_json_schema(), ensure_ascii=False)
    full_system = f"{system}\n\nAnswer with one JSON object only, matching this JSON schema:\n{schema}"
    current = prompt
    last_error = ""
    for attempt in (1, 2):
        raw = llm.generate(task, full_system, current, json_mode=True)
        if log is not None:
            log.calls.append(LLMCall(task, current, raw, attempt, _provider(llm)))
        try:
            parsed = model.model_validate_json(_strip_fences(raw))
        except ValidationError as err:
            last_error = str(err)
        else:
            problems = check(parsed) if check else []
            if not problems:
                return parsed
            last_error = "; ".join(problems)
        if attempt == 1:
            current = (
                f"{prompt}\n\nYour previous answer was not valid:\n{last_error}\nAnswer again with valid JSON only."
            )
    raise LLMOutputError(f"{task}: invalid answer after a retry: {last_error}")


def ask_text(llm: LLMClient, task: str, system: str, prompt: str, log: CallLog | None = None) -> str:
    """Ask ``llm`` for free text."""
    raw = llm.generate(task, system, prompt, json_mode=False)
    if log is not None:
        log.calls.append(LLMCall(task, prompt, raw, 1, _provider(llm)))
    return _strip_thinking(raw)


class GeminiClient:
    """Gemini through the ``google-genai`` SDK (``pip install contextcue[llm]``).

    The key comes from ``api_key`` or the ``GEMINI_API_KEY`` environment
    variable; the model from ``model`` or ``CONTEXTCUE_GEMINI_MODEL``.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        retry_delays: Sequence[float] = RETRY_DELAYS,
    ) -> None:
        try:
            from google import genai
        except ImportError as err:  # pragma: no cover - depends on the extra
            raise ImportError("GeminiClient needs the [llm] extra: pip install 'contextcue[llm]'") from err
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ValueError("no Gemini API key: pass api_key or set GEMINI_API_KEY")
        self.model = model or os.environ.get("CONTEXTCUE_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.name = f"gemini:{self.model}"
        self.temperature = temperature
        self.retry_delays = tuple(retry_delays)
        self._client = genai.Client(api_key=key)

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:  # pragma: no cover - network
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self.temperature,
            response_mime_type="application/json" if json_mode else "text/plain",
        )

        def call() -> str:
            response = self._client.models.generate_content(model=self.model, contents=prompt, config=config)
            return response.text or ""

        return call_with_retries(call, self.retry_delays)


Handler = Callable[[str, str, str], "str | dict[str, Any]"]


class ScriptedLLM:
    """An LLM that answers from ``handler(task, system, prompt)``.

    The handler may return a string or a dict; a dict is sent back as JSON.
    """

    def __init__(self, handler: Handler, name: str = "scripted") -> None:
        self.handler = handler
        self.name = name
        self.calls: list[tuple[str, str]] = []

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        self.calls.append((task, prompt))
        out = self.handler(task, system, prompt)
        return json.dumps(out, ensure_ascii=False) if isinstance(out, dict) else out


class ProviderHTTPError(RuntimeError):
    """An HTTP error from an OpenAI-compatible provider; ``code`` drives :func:`call_with_retries`."""

    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"HTTP {code}: {detail}")
        self.code = code


class OpenAICompatibleClient:
    """Any provider with an OpenAI-style ``/chat/completions`` endpoint.

    Groq, OpenRouter and a local Ollama all speak it, so one client covers them
    (see :data:`PROVIDERS`). Uses ``httpx``, installed with the ``[llm]`` extra.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        name: str | None = None,
        temperature: float = 0.2,
        timeout: float = 60.0,
        retry_delays: Sequence[float] = RETRY_DELAYS,
        transport: Any = None,
        sleep: Callable[[float], None] | None = None,
        no_think: bool | None = None,
    ) -> None:
        import httpx

        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = httpx.Client(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout, transport=transport)
        self.model = model
        self.name = name or f"{base_url}:{model}"
        self.temperature = temperature
        self.retry_delays = tuple(retry_delays)
        self._sleep = sleep
        # Qwen3 reasons at length before answering unless told not to; our steps do not need it,
        # and on a laptop it doubles the time of a turn.
        self.no_think = model.lower().startswith("qwen3") if no_think is None else no_think

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        import httpx

        if self.no_think:
            prompt = f"{prompt}\n/no_think"
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        def call() -> str:
            try:
                r = self._http.post("/chat/completions", json=body)
            except httpx.TransportError as err:  # not reachable (e.g. Ollama not running): treat as busy
                raise ProviderHTTPError(503, f"cannot reach {self.name}: {err}") from err
            if r.status_code >= 400:
                raise ProviderHTTPError(r.status_code, r.text[:300])
            content = r.json()["choices"][0]["message"].get("content")
            return str(content or "")

        return call_with_retries(call, self.retry_delays, self._sleep)


class FallbackLLM:
    """Try several clients in order; move to the next one when a provider is busy or out of quota.

    ``last_provider`` names the client that answered the last call, for the trace.
    """

    def __init__(self, clients: Sequence[LLMClient]) -> None:
        if not clients:
            raise ValueError("FallbackLLM needs at least one client")
        self.clients = list(clients)
        self.name = " → ".join(c.name for c in self.clients)
        self.last_provider = ""

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        error: LLMUnavailableError | None = None
        for client in self.clients:
            try:
                out = client.generate(task, system, prompt, json_mode=json_mode)
            except LLMUnavailableError as err:
                error = err
                continue
            self.last_provider = client.name
            return out
        assert error is not None
        raise error


#: Claude models the ``claude`` command resolves to the latest of each family.
CLAUDE_CODE_MODELS = ("haiku", "sonnet", "opus")
#: Environment variables that would make the ``claude`` command bill an API key instead of the user's login.
_API_CREDENTIALS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


#: System prompt of a warm ``claude`` process: the step's own instructions travel in the message.
_WARM_SYSTEM = (
    "You are one step of a software pipeline. Each message starts with the instructions for that "
    "request, then its input after a line of dashes. Follow the instructions exactly and answer "
    "with only what they ask for."
)


class _WarmPool:
    """``claude`` processes started ahead of time, each used for one request.

    Starting ``claude`` costs about two seconds; a process started earlier answers
    as soon as the message arrives. A process is used once and then ended, so no
    conversation carries over from one request to the next. A background thread
    keeps ``size`` ready, and every so often ends the ones near ``max_age`` and
    starts new ones, so a request rarely finds only old processes. With no request
    for ``idle`` seconds (a model nobody uses any more), none are renewed: the last
    ones end when they grow old, and the next request or :meth:`fill` starts again.
    """

    def __init__(self, spawn: Callable[[], Any], size: int, max_age: float, idle: float = 600.0) -> None:
        import threading

        self._spawn = spawn
        self.size = size
        self.max_age = max_age
        self._lock = threading.Lock()
        self._ready: list[tuple[Any, float]] = []
        self._filling = False
        self._closed = False
        self._timer: Any = None
        self.idle = idle
        self.last_used = time.monotonic()
        self.background = True  # False fills in the caller's thread and sets no timer (tests)

    def take(self) -> Any | None:
        """A live process, or None if none is ready; a replacement starts either way."""
        now = time.monotonic()
        self.last_used = now
        found = None
        stale = []
        with self._lock:
            while self._ready and found is None:
                proc, born = self._ready.pop(0)
                if proc.poll() is None and now - born < self.max_age:
                    found = proc
                else:
                    stale.append(proc)
        for proc in stale:
            _end(proc)
        self.fill()
        return found

    def fill(self, wait: bool = False, use: bool = False) -> None:
        """Start processes until ``size`` are ready, in a background thread unless ``wait``.

        ``use`` counts as a request: a model just picked gets its processes even after a long idle time.
        """
        import threading

        if use:
            self.last_used = time.monotonic()
        with self._lock:
            if self._filling or self._closed:
                return
            self._filling = True
        if wait or not self.background:
            self._fill()
        else:
            threading.Thread(target=self._fill, name="claude-warm", daemon=True).start()

    def _fill(self) -> None:
        try:
            # at most ``size`` starts per fill: a claude that dies at once must not be restarted in a loop
            for _ in range(self.size):
                now = time.monotonic()
                with self._lock:
                    if self._closed:
                        return
                    keep = self.max_age * 0.8  # replaced a little before a request would find them too old
                    alive = [(p, b) for p, b in self._ready if p.poll() is None and now - b < keep]
                    stale = [p for p, b in self._ready if (p, b) not in alive]
                    self._ready = alive
                    in_use = now - self.last_used < self.idle
                    missing = self.size - len(alive) if in_use else 0
                for proc in stale:
                    _end(proc)
                if missing <= 0:
                    return
                try:
                    proc = self._spawn()
                except OSError:
                    return
                with self._lock:
                    if self._closed:
                        _end(proc)
                        return
                    self._ready.append((proc, time.monotonic()))
        finally:
            with self._lock:
                self._filling = False
                # keep renewing while in use; when idle, wake once more only to end the last old ones
                if self.background and not self._closed and (self._ready or _in_use(self)):
                    self._refresh()

    def _refresh(self) -> None:
        import threading

        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self.max_age * 0.4, self.fill)
        self._timer.daemon = True
        self._timer.start()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._timer is not None:
                self._timer.cancel()
            ready, self._ready = self._ready, []
        for proc, _ in ready:
            _end(proc)


def _in_use(pool: _WarmPool) -> bool:
    return time.monotonic() - pool.last_used < pool.idle


def _end(proc: Any) -> None:
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:  # already gone, or not ours to wait for
        pass


class ClaudeCodeClient:
    """Claude through the user's own Claude Code login: each call runs ``claude -p``.

    Nothing here reads Claude Code's credentials: the installed ``claude`` command
    answers, signed in as the user, exactly as when they use it in a terminal.
    It runs with no tools, no MCP servers, no settings files and no saved
    session, from an empty folder, so only the system prompt and the prompt
    reach the model. API keys are removed from its environment so that it uses
    the login and not a key. ``runner`` replaces :func:`subprocess.run` in tests.

    With ``warm`` above zero, that many processes are started ahead of time and
    each answers one request, which saves the two seconds ``claude`` takes to
    start; a request finds the cold path if none is ready. ``spawner`` replaces
    :class:`subprocess.Popen` for those processes in tests, and ``prewarm=False``
    waits for the first request before starting any.
    """

    def __init__(
        self,
        model: str = "sonnet",
        cli: str | None = None,
        timeout: float = 90.0,
        runner: Callable[..., Any] | None = None,
        effort: str | None = "low",
        warm: int = 0,
        max_age: float = 480.0,
        spawner: Callable[..., Any] | None = None,
        prewarm: bool = True,
    ) -> None:
        import shutil
        import subprocess

        path = cli or shutil.which("claude")
        if not path:
            raise ValueError("the claude command is not installed: see https://claude.com/claude-code")
        self.cli = path
        self.model = model
        self.name = f"claude-code:{model}"
        self.timeout = timeout
        self.effort = effort  # short steps in a spoken conversation: answer fast
        self._run = runner or subprocess.run
        self._popen = spawner or subprocess.Popen
        self._pool: _WarmPool | None = None
        self._folder: str | None = None
        if warm > 0:
            import atexit
            import tempfile

            self._folder = tempfile.mkdtemp(prefix="contextcue-claude-")
            self._pool = _WarmPool(self._spawn, size=warm, max_age=max_age)
            if prewarm:
                self._pool.fill()
            atexit.register(self.close)

    def command(self, system: str, stream: bool = False) -> list[str]:
        output = (
            ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
            if stream
            else ["--output-format", "json"]
        )
        return [
            self.cli,
            "-p",
            "--model",
            self.model,
            "--system-prompt",
            system,
            "--tools",
            "",
            *output,
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--strict-mcp-config",
            *(["--effort", self.effort] if self.effort else []),
        ]

    def _env(self) -> dict[str, str]:
        return {k: v for k, v in os.environ.items() if k not in _API_CREDENTIALS}

    def _spawn(self) -> Any:
        import subprocess

        return self._popen(
            self.command(_WARM_SYSTEM, stream=True),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=self._folder,
            env=self._env(),
        )

    def prewarm(self) -> None:
        """Have processes ready for a request soon (a call just picked this model)."""
        if self._pool is not None:
            self._pool.fill(use=True)

    def close(self) -> None:
        """End the processes kept warm."""
        import shutil

        if self._pool is not None:
            self._pool.close()
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)
            self._folder = None

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        proc = self._pool.take() if self._pool is not None else None
        if proc is not None:
            data = self._ask_warm(proc, system, prompt)
            if data is not None:
                return self._result(data)
        return self._result(self._ask_cold(system, prompt))

    def _ask_warm(self, proc: Any, system: str, prompt: str) -> dict[str, Any] | None:
        """The result event of a warm process, or None if it gave none (the cold path follows)."""
        import subprocess

        content = f"{system}\n\n----------\n\n{prompt}"
        message = json.dumps({"type": "user", "message": {"role": "user", "content": content}})
        try:
            out, _ = proc.communicate(message + "\n", timeout=self.timeout)
        except subprocess.TimeoutExpired as err:
            _end(proc)
            raise LLMUnavailableError("busy", f"{self.name} did not answer in {self.timeout:.0f} s") from err
        except (OSError, ValueError):
            _end(proc)
            return None
        for line in (out or "").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                return event
        return None

    def _ask_cold(self, system: str, prompt: str) -> dict[str, Any]:
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory(prefix="contextcue-claude-") as cwd:
            try:
                done = self._run(
                    self.command(system),
                    input=prompt,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    cwd=cwd,
                    env=self._env(),
                )
            except subprocess.TimeoutExpired as err:
                raise LLMUnavailableError("busy", f"{self.name} did not answer in {self.timeout:.0f} s") from err
            except OSError as err:
                raise LLMUnavailableError("busy", f"cannot run {self.cli}: {err}") from err
        try:
            data = json.loads(done.stdout)
        except (json.JSONDecodeError, TypeError):
            data = None
        if not isinstance(data, dict):
            detail = (done.stderr or done.stdout or "no output").strip()[:300]
            raise LLMUnavailableError("busy", f"{self.name}: {detail}")
        return data

    def _result(self, data: dict[str, Any]) -> str:
        if data.get("is_error"):
            status = data.get("api_error_status")
            text = str(data.get("result") or "")
            kind = "quota" if status == 429 or "limit" in text.lower() else "busy"
            raise LLMUnavailableError(kind, f"{self.name}: {text[:300]}")
        return str(data.get("result") or "")


#: Claude API models offered in the settings; the first is the default.
CLAUDE_API_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")
#: Models with a server-side fallback when a safety classifier declines a request.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}


class AnthropicClient:
    """Claude through the Claude API (``pip install 'contextcue[claude]'``).

    Credentials come from the SDK's usual places: ``ANTHROPIC_API_KEY``, or a
    profile from ``ant auth login``. Effort is ``low`` by default: the steps are
    short and a spoken conversation needs a fast answer. ``client`` replaces the
    SDK client in tests.
    """

    def __init__(
        self,
        model: str = CLAUDE_API_MODELS[0],
        effort: str = "low",
        max_tokens: int = 16000,
        client: Any = None,
    ) -> None:
        if client is None:
            try:
                import anthropic
            except ImportError as err:  # pragma: no cover - depends on the extra
                raise ImportError("AnthropicClient needs the [claude] extra: pip install 'contextcue[claude]'") from err
            client = anthropic.Anthropic()
        self._client = client
        self.model = model
        self.name = f"anthropic:{model}"
        self.effort = effort
        self.max_tokens = max_tokens

    def generate(self, task: str, system: str, prompt: str, *, json_mode: bool) -> str:
        args: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": self.effort},
        }
        try:
            if self.model in _FALLBACK_MODELS:
                response = self._client.beta.messages.create(
                    **args, betas=["server-side-fallback-2026-07-01"], fallbacks="default"
                )
            else:
                response = self._client.messages.create(**args)
        except Exception as err:  # the SDK has already retried what retrying can help
            status = getattr(err, "status_code", None)
            if status == 429:
                raise LLMUnavailableError("quota", f"{self.name}: {err}") from err
            if status is None or status >= 500:
                raise LLMUnavailableError("busy", f"{self.name}: {err}") from err
            raise
        return "".join(block.text for block in response.content if getattr(block, "type", "") == "text")


#: OpenAI-compatible providers with a free tier or running locally:
#: (base URL, environment variable with the key, environment variable with the model, default model).
PROVIDERS: dict[str, tuple[str, str | None, str, str]] = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "CONTEXTCUE_GROQ_MODEL", "openai/gpt-oss-120b"),
    "openrouter": (
        "https://openrouter.ai/api/v1",
        "OPENROUTER_API_KEY",
        "CONTEXTCUE_OPENROUTER_MODEL",
        "openai/gpt-oss-20b:free",
    ),
    "ollama": ("http://localhost:11434/v1", None, "CONTEXTCUE_OLLAMA_MODEL", "qwen3:8b"),
}
DEFAULT_ORDER = ("gemini", "groq", "openrouter", "ollama")


def _available(provider: str, env: dict[str, str]) -> bool:
    if provider == "gemini":
        return bool(env.get("GEMINI_API_KEY"))
    if provider not in PROVIDERS:
        return False
    _, key_var, model_var, _ = PROVIDERS[provider]
    if key_var is None:  # local: only when asked for, by model or by name
        return bool(env.get(model_var))
    return bool(env.get(key_var))


def make_client(provider: str, env: dict[str, str], gemini_model: str | None = None, quick: bool = False) -> LLMClient:
    """One client by provider name. ``quick`` retries once only, for use before a fallback."""
    delays = (2.0,) if quick else RETRY_DELAYS
    if provider == "gemini":
        return GeminiClient(api_key=env.get("GEMINI_API_KEY"), model=gemini_model, retry_delays=delays)
    base, key_var, model_var, default = PROVIDERS[provider]
    model = env.get(model_var) or default
    key = env.get(key_var) if key_var else None
    return OpenAICompatibleClient(base, model, key, name=f"{provider}:{model}", retry_delays=delays)


def llm_from_env(gemini_model: str | None = None, env: dict[str, str] | None = None) -> LLMClient | None:
    """The LLM configured in the environment, or ``None``.

    ``CONTEXTCUE_LLM`` lists providers in order, e.g. ``gemini,groq``; without it,
    every provider with a key is used in the order of :data:`DEFAULT_ORDER`
    (Ollama only if ``CONTEXTCUE_OLLAMA_MODEL`` is set). With more than one, the
    next is used when the previous is busy or out of quota.
    """
    env = dict(os.environ if env is None else env)
    wanted = [p.strip() for p in env.get("CONTEXTCUE_LLM", "").split(",") if p.strip()]
    if wanted:
        unknown = [p for p in wanted if p != "gemini" and p not in PROVIDERS]
        if unknown:
            raise ValueError(f"unknown LLM provider(s) {unknown}; use gemini, {', '.join(PROVIDERS)}")
        order = [p for p in wanted if p == "ollama" or _available(p, env)]
    else:
        order = [p for p in DEFAULT_ORDER if _available(p, env)]
    if not order:
        return None
    quick = len(order) > 1
    clients = [make_client(p, env, gemini_model, quick=quick and i < len(order) - 1) for i, p in enumerate(order)]
    return clients[0] if len(clients) == 1 else FallbackLLM(clients)
