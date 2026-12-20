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


@dataclass
class CallLog:
    """Every LLM exchange of one agent turn, in order."""

    calls: list[LLMCall] = field(default_factory=list)


def _strip_fences(text: str) -> str:
    """Remove a Markdown code fence around a JSON answer, if the model added one."""
    match = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    return match.group(1).strip() if match else text.strip()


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
            log.calls.append(LLMCall(task=task, prompt=current, response=raw, attempt=attempt))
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
        log.calls.append(LLMCall(task=task, prompt=prompt, response=raw, attempt=1))
    return raw.strip()


class GeminiClient:
    """Gemini through the ``google-genai`` SDK (``pip install contextcue[llm]``).

    The key comes from ``api_key`` or the ``GEMINI_API_KEY`` environment
    variable; the model from ``model`` or ``CONTEXTCUE_GEMINI_MODEL``.
    """

    def __init__(self, api_key: str | None = None, model: str | None = None, temperature: float = 0.2) -> None:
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

        return call_with_retries(call)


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


def llm_from_env() -> LLMClient | None:
    """A :class:`GeminiClient` when ``GEMINI_API_KEY`` is set, otherwise ``None``."""
    if os.environ.get("GEMINI_API_KEY"):
        return GeminiClient()
    return None
