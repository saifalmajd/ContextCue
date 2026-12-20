# Tests

## Running them

```bash
pip install -e "packages/contextcue[server,mcp,ui,llm,voice,dev]"
cd packages/contextcue
pytest                                                    # in-memory store; Neo4j tests skip
docker compose up -d --wait neo4j
CONTEXTCUE_NEO4J_URI=bolt://127.0.0.1:7687 pytest         # every store
ruff check src tests scripts && ruff format --check src tests scripts && mypy
cd ../contextcue-js && npm ci && npm test                 # TypeScript client
```

No test needs a network, a key or a microphone. The local-Whisper tests run only when faster-whisper and its cached `base` model are present (they set `HF_HUB_OFFLINE=1` so they never download); otherwise they skip. The `say` test runs on macOS only.

## What they cover

| File | Covers |
|---|---|
| `test_ontology.py`, `test_seed.py`, `test_pathways.py`, `test_feasibility.py`, `test_engine.py` | the ontology, the synthetic seed, the three pathway queries, the feasibility rules and the ordering, on both stores |
| `test_determinism.py`, `test_sweep.py` | byte-identical decisions; 5,940 contexts with no hard-constraint violation |
| `test_enrichment.py` | experiences and state writes |
| `test_server.py`, `test_mcp.py`, `test_cli.py`, `test_package.py` | the HTTP API and its committed OpenAPI schema, MCP, the CLI, and the rule that the core imports no adapter |
| `test_agent.py` | OCC appraisal, the LLM steps, retries, provider fallback |
| `test_boundary.py` | the decision boundary: malformed output, refusals, an LLM insisting on an excluded strategy (low battery, a declined activity), the apology after a robot mistake, Gemini handing over to Ollama, both providers down before and after reading |
| `test_ui.py` | the interface's session logic and that the page builds |
| `test_voice.py` | the bundled clips, silence detection, the simulated recogniser (also after re-encoding), a voice turn equal to the typed turn in English and Italian, Italian speech on an English page, the transcript kept out of saved experiences, no audio, silence, too long, timeout, cancel, recogniser and speech failures, every LLM down; local Whisper on three clips; `say` leaves no file |
| `test_interests.py` | active interests from the context on both stores, the nature preset changing the choice and the trace, safety still winning, unknown ids refused, what-if, determinism, presets in the session |
| `test_conversation.py` | small talk never reaches the engine, a real situation still does, history changes the wording but not the decision, `respond()` never returns small talk, fallbacks when the LLM fails, the spoken-style and formal "Lei" rules in the prompts |
| `test_call.py` | the call page's WebSocket: typed small talk, a spoken clip and browser PCM, silence ignored, too long, an interruption that drops the rest of the reply, the LLM down, a failing voice, feedback, the console mount, the command; Kokoro and Gemini voices with fakes; sentence splitting |
| `test_robot.py` | the adapter protocol (and that no adapter moves the robot), a supervised turn on the simulator, the robot's state in the decision, a disconnect at connect, listen and speak, the operator's veto, nothing heard, a failing safe stop, the desktop adapter without a microphone and with a given clip, the `contextcue-robot` command |

## Latest results

Measured on 2026-12-20 on an Apple M1 Max, Python 3.11.15, Gradio 6.34, Neo4j 5 in Docker, with every extra installed:

| Check | Result |
|---|---|
| `pytest` with Neo4j | **334 passed**, 0 skipped, 36 s |
| CI's install (`[server,mcp,ui,dev]`), Python 3.11 and 3.13, with Neo4j | 331 passed, 3 skipped (local Whisper), coverage 90.9% against the 90% gate; lint, `mypy` and the demo step pass on both. Python 3.12 was not available locally |
| Without `[ui]` (`[server,mcp,dev]`) | 286 passed, 6 skipped: the voice, robot and interface tests skip because numpy or Gradio is missing |
| `pytest` without Neo4j, without `[mcp]` | 233 passed, 88 skipped |
| Line and branch coverage of `contextcue` | 91.6% (the voice and robot packages 66–100%; the desktop audio paths need hardware). `ui/app.py`, the Gradio layout and event wiring, is left out of the total: its logic is in the tested `ui/session.py`, and the page is checked by hand and through its API. Counting it, the total is 88% |
| `ruff check`, `ruff format --check`, `mypy --strict` | clean (45 source files) |
| TypeScript client | 15 passed, 1 skipped (the live-server integration test, which runs when `CONTEXTCUE_URL` is set) |
| README voice quickstart, fresh clone and venv (Python 3.11) | install 32 s; `contextcue-robot` turns with local Whisper: both clips heard correctly, safe stop done, exit 0; `contextcue-ui` answered 200 and a spoken Italian clip came back as a video-call suggestion with an Italian reply |
| README robot command with `--stt simulated`, offline (`HF_HUB_OFFLINE=1`, empty model cache) | both turns ok, safe stop done, exit 0. The same without `--stt simulated` ends each turn as `stt_failed` with a spoken "could you say it again" and the safe stop, because Whisper's model is not cached |
| Wheel in a fresh Python 3.13 venv with `[ui]` only | `contextcue-robot` and `contextcue-ui` run, on the simulated recogniser, labelled as such |
| Server image (`docker compose build server`) | builds; `POST /v1/decide` with `active_interests` chose `suggest_gardening`, `interest_source: context` |

Since the call page (same machine, under heavy load from other work):

| Check | Result |
|---|---|
| Every extra, Neo4j, Python 3.11 | **386 passed**, coverage 92% |
| CI's install (`[server,mcp,ui,dev]`), Python 3.13, with Neo4j | 382 passed, 4 skipped (Whisper and Kokoro not installed); coverage 91.2% against the 90% gate; ruff, `mypy --strict` (48 files) and the demo step pass |
| `contextcue-call --download-voice` into an empty folder, then a turn with `HF_HUB_OFFLINE=1` | 354 MB in about 4 minutes; the turn was heard, decided and spoken with no network access |
| Wheel rebuilt | `twine check` passes; the call page's files are in it |
| Call page in headless Chrome, fake microphone | English: heard, decided and spoken, back to listening by itself. Italian with an interruption: the robot stopped and answered the new utterance (see [voice.md](voice.md#results-so-far)) |

## By hand

| Check | Result |
|---|---|
| A voice turn in the browser (headless Chrome, test clip `[it] Ha appena chiamato…`) | heard, decided (`suggest_video_call_family`), answered and spoken in Italian; see [the screenshot](assets/voice-turn.png) |
| The same through the page's API with an uploaded WAV | full turn; the upload was deleted at once; the reply audio was deleted between five and six minutes later |
| Local Whisper on all six clips, scripted LLM | all six decided as their typed sentence; silence refused |
| Local Whisper and Ollama `qwen3:4b` | the transcripts were right, but every turn hit the 120 s limit: the model reasons before answering, and neither `reasoning_effort: none` nor `think: false` turned that off on Ollama 0.40. The robot said it took too long and decided nothing |
| Gemini | **not run**: no key was used |
| A real robot | **not run**: the robot is not confirmed |
