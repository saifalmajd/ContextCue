"""Packaging rules: the core never imports the server, MCP, the agent layer, the UI, voice, robot adapters,
the call page, FastAPI or an LLM client."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import contextcue

SRC = Path(contextcue.__file__).resolve().parent
ADAPTERS = {"server", "mcp", "agent", "ui", "voice", "robot", "call"}
CORE = [p for p in SRC.rglob("*.py") if not (ADAPTERS & set(p.relative_to(SRC).parts))]
FORBIDDEN = {
    "fastapi",
    "uvicorn",
    "starlette",
    "mcp",
    "contextcue.server",
    "contextcue.mcp",
    "contextcue.agent",
    "contextcue.ui",
    "contextcue.voice",
    "contextcue.robot",
    "contextcue.call",
    "kokoro_onnx",
    "gradio",
    "numpy",
    "faster_whisper",
    "sounddevice",
    "subprocess",
    "openai",
    "anthropic",
    "google",
    "httpx",
    "requests",
    "urllib",
    "socket",
    "random",
    "time",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_core_modules_import_nothing_forbidden() -> None:
    for path in CORE:
        bad = {n for n in _imports(path) if n in FORBIDDEN or n.split(".")[0] in FORBIDDEN}
        bad -= {"contextcue"}
        # cli.py starts the server only when asked, through uvicorn's import string.
        if path.name == "cli.py":
            bad -= {"uvicorn"}
        assert not bad, f"{path.relative_to(SRC)} imports {sorted(bad)}"


def test_importing_the_core_loads_no_server_code() -> None:
    code = (
        "import sys, contextcue, contextcue.cli, contextcue.demo;"
        "contextcue.decide({'robot_id': 'aria', 'event': {'type': 'user_requests_help'}});"
        "bad = [m for m in sys.modules if m.split('.')[0] in ('fastapi', 'starlette', 'mcp', 'uvicorn')"
        " or m.startswith(('contextcue.server', 'contextcue.mcp', 'contextcue.agent', 'contextcue.ui',"
        " 'contextcue.voice', 'contextcue.robot', 'contextcue.call'))"
        " or m.split('.')[0] in ('google', 'gradio', 'numpy', 'faster_whisper', 'kokoro_onnx')];"
        "print(','.join(bad))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""


def test_package_is_typed() -> None:
    assert (SRC / "py.typed").exists()


def test_version_is_semver() -> None:
    parts = contextcue.__version__.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
