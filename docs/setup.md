# Setup and configuration

## Requirements

- Python 3.11, 3.12 or 3.13.
- Docker, only for Neo4j and the server image. Everything else runs on the in-memory store.
- For voice: macOS `say` or Linux `espeak-ng` for speech output (both free and local). For local speech recognition, the `[voice]` extra.
- Node 20 or later, only for the TypeScript client.

## Install

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e "packages/contextcue[ui,llm,voice,dev]"
```

| Extra | Adds | Needed for |
|---|---|---|
| none | the engine, ontology, seed, stores, `contextcue` CLI | decisions from structured contexts |
| `server` | FastAPI, uvicorn | `contextcue serve`, the HTTP API, Docker image |
| `mcp` | the MCP SDK | `contextcue-mcp` |
| `llm` | google-genai, httpx | `contextcue-agent`, LLM providers |
| `ui` | Gradio (and the `llm` packages) | `contextcue-ui`, `contextcue-robot` |
| `voice` | faster-whisper, numpy | real speech recognition on this computer; without it, the simulated recogniser |
| `dev` | pytest, ruff, mypy | the tests and checks |

The first use of Whisper downloads its `base` model (about 140 MB) from Hugging Face. After that, set `HF_HUB_OFFLINE=1` to make sure it never goes online.

## Command-line entry points

| Command | What it does |
|---|---|
| `contextcue` | seed, demo, decide, explain, schema, export-owl, serve |
| `contextcue-agent` | the agent layer from the terminal: `demo`, `say "..."` |
| `contextcue-ui` | the Gradio interface; `--stt auto\|whisper\|simulated\|off`, `--tts auto\|say\|espeak\|simulated\|off`, `--offline-demo`, `--store`, `--host`, `--port` |
| `contextcue-robot` | supervised voice turns on a robot adapter (see [voice.md](voice.md)) |
| `contextcue-mcp` | the MCP server over stdio |

`contextcue-ui` binds to 127.0.0.1 by default. `--share` creates a temporary public Gradio link: do not use it with real users or real data.

## Environment variables

Nothing is required for the offline demo. Keys stay in your shell or a local, untracked `.env`; none is ever written to the repository or the logs.

| Variable | Default | Used by |
|---|---|---|
| `CONTEXTCUE_STORE` | `neo4j` (`--store memory` or `memory` here: the seed in process, no Docker) | which graph store |
| `CONTEXTCUE_NEO4J_URI` | `bolt://127.0.0.1:7687` | Neo4j store; also turns on the Neo4j tests |
| `CONTEXTCUE_NEO4J_USER`, `CONTEXTCUE_NEO4J_PASSWORD`, `CONTEXTCUE_NEO4J_DATABASE` | none (compose runs without auth) | Neo4j store |
| `CONTEXTCUE_API_TOKEN` | unset: no auth, for 127.0.0.1 | HTTP server bearer token |
| `GEMINI_API_KEY` | unset | Gemini (free tier) |
| `CONTEXTCUE_GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model |
| `GROQ_API_KEY`, `CONTEXTCUE_GROQ_MODEL` | unset, `openai/gpt-oss-120b` | Groq |
| `OPENROUTER_API_KEY`, `CONTEXTCUE_OPENROUTER_MODEL` | unset, `openai/gpt-oss-20b:free` | OpenRouter |
| `CONTEXTCUE_OLLAMA_MODEL` | unset (Ollama off) | a local Ollama, e.g. `qwen3:4b` |
| `CONTEXTCUE_LLM` | every provider with a key, in the order above | the provider chain, e.g. `gemini,ollama` |
| `CONTEXTCUE_WHISPER_MODEL` | `base` | Whisper model size (`tiny`, `base`, `small`, ...) |
| `CONTEXTCUE_TTS_VOICE_EN`, `CONTEXTCUE_TTS_VOICE_IT` | `Samantha`, `Alice` | macOS voices |
| `HF_HUB_OFFLINE` | unset | `1`: Whisper never downloads |
| `GRADIO_TEMP_DIR` | the system temp folder | where Gradio keeps uploaded and generated audio, briefly (see [privacy.md](privacy.md)) |

## Neo4j

```bash
docker compose up -d --wait neo4j
contextcue seed                       # refuses to overwrite a non-empty graph without --reset
contextcue-ui --store neo4j
```

The graph must hold the same robot, goals, events and interests as the seed, because the agent layer and the presets read their catalogues from the seed.
