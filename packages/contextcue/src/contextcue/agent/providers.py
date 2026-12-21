"""The language models a page can offer, and how to build one from a spec such as ``claude:haiku``.

A spec is ``provider:model``, or ``demo`` for the scripted offline demo. Which
providers are usable depends on this computer: the ``claude`` command for a
Claude Code login, a key in the environment for the hosted APIs. Keys are only
ever read from the environment; nothing here asks for one or stores one.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from contextcue.agent.llm import (
    CLAUDE_API_MODELS,
    CLAUDE_CODE_MODELS,
    DEFAULT_GEMINI_MODEL,
    PROVIDERS,
    AnthropicClient,
    ClaudeCodeClient,
    GeminiClient,
    LLMClient,
    make_client,
)

#: In the order the settings list them.
PROVIDER_IDS = ("demo", "claude", "anthropic", "gemini", "groq", "openrouter", "ollama")
#: Providers that send what the user says, as text, to someone else's servers.
HOSTED = {"claude", "anthropic", "gemini", "groq", "openrouter"}


@dataclass(frozen=True)
class Provider:
    id: str
    available: bool
    models: tuple[str, ...]
    needs: str = ""  # what to do to make it available

    @property
    def hosted(self) -> bool:
        return self.id in HOSTED

    @property
    def default(self) -> str:
        return self.models[0]

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "available": self.available,
            "hosted": self.hosted,
            "models": list(self.models),
            "needs": self.needs,
        }


def _anthropic_ready(env: Mapping[str, str], home: Path) -> bool:
    """A key in the environment, or a profile from ``ant auth login`` (only its folder is looked at)."""
    if env.get("ANTHROPIC_API_KEY") or env.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    config = Path(env["XDG_CONFIG_HOME"]) if env.get("XDG_CONFIG_HOME") else home / ".config"
    return (config / "anthropic").is_dir()


def _installed(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


def providers(
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] | None = None,
    home: Path | None = None,
    installed: Callable[[str], bool] = _installed,
) -> list[Provider]:
    """Every provider, with whether it can be used here and the models it offers."""
    env = os.environ if env is None else env
    which = which or shutil.which  # looked up at call time, so tests can replace it
    home = home or Path.home()
    out = [Provider("demo", True, ("scripted",))]
    out.append(
        Provider(
            "claude",
            bool(which("claude")),
            CLAUDE_CODE_MODELS,
            "install Claude Code and sign in (claude, then /login)",
        )
    )
    if not installed("anthropic"):
        needs, ready = "pip install 'contextcue[claude]', then set ANTHROPIC_API_KEY or run ant auth login", False
    else:
        needs, ready = "set ANTHROPIC_API_KEY or run ant auth login", _anthropic_ready(env, home)
    out.append(Provider("anthropic", ready, CLAUDE_API_MODELS, needs))
    gemini = env.get("CONTEXTCUE_GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    out.append(Provider("gemini", bool(env.get("GEMINI_API_KEY")), (gemini,), "set GEMINI_API_KEY"))
    for pid in ("groq", "openrouter", "ollama"):
        _, key_var, model_var, default = PROVIDERS[pid]
        model = env.get(model_var) or default
        if key_var:
            out.append(Provider(pid, bool(env.get(key_var)), (model,), f"set {key_var}"))
        else:  # local: offered once a model is named
            out.append(Provider(pid, bool(env.get(model_var)), (model,), f"run Ollama and set {model_var}"))
    return out


def parse_spec(spec: str | None) -> tuple[str, str] | None:
    """``("claude", "haiku")`` for ``claude:haiku``; ``None`` when ``spec`` names no provider."""
    if not spec:
        return None
    if spec == "demo":
        return ("demo", "scripted")
    provider, sep, model = spec.partition(":")
    if not sep or provider not in PROVIDER_IDS or not model:
        return None
    return (provider, model)


def is_spec(spec: str | None) -> bool:
    return parse_spec(spec) is not None


def default_spec(provider: str, env: Mapping[str, str] | None = None) -> str:
    found = next(p for p in providers(env) if p.id == provider)
    return "demo" if provider == "demo" else f"{provider}:{found.default}"


def allowed(spec: str, env: Mapping[str, str] | None = None) -> bool:
    """Whether the settings may pick ``spec``: the provider is usable here and offers that model."""
    parsed = parse_spec(spec)
    if parsed is None:
        return False
    found = {p.id: p for p in providers(env)}.get(parsed[0])
    return bool(found and found.available and parsed[1] in found.models)


def _count(value: str | None, default: int) -> int:
    try:
        return max(0, min(4, int(value))) if value not in (None, "") else default
    except ValueError:
        return default


def make_llm(spec: str, env: Mapping[str, str] | None = None) -> LLMClient:
    """The client for ``spec``. Raises ``ValueError`` for a spec that names no provider."""
    parsed = parse_spec(spec)
    if parsed is None:
        raise ValueError(f"not a model spec: {spec!r} (use demo, or provider:model with one of {PROVIDER_IDS})")
    provider, model = parsed
    env = dict(os.environ if env is None else env)
    if provider == "demo":
        from contextcue.agent.demo import scripted_llm

        return scripted_llm()
    if provider == "claude":
        # processes started ahead of time (default 2); 0 starts each one on demand
        return ClaudeCodeClient(model, warm=_count(env.get("CONTEXTCUE_CLAUDE_WARM"), 2))
    if provider == "anthropic":
        return AnthropicClient(model)
    if provider == "gemini":
        return GeminiClient(api_key=env.get("GEMINI_API_KEY"), model=model)
    _, _, model_var, _ = PROVIDERS[provider]
    return make_client(provider, {**env, model_var: model})


def describe_spec(spec: str | None) -> dict[str, object]:
    """What the page says about the model a call uses: whether it is scripted, and whether words leave the computer."""
    parsed = parse_spec(spec)
    if parsed is None:
        return {"model": spec, "scripted": False, "hosted": False}
    return {"model": spec, "scripted": parsed[0] == "demo", "hosted": parsed[0] in HOSTED}
