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
| `test_robot.py` | the adapter protocol (and that no adapter moves the robot), a supervised turn on the simulator, the robot's state in the decision, a disconnect at connect, listen and speak, the operator's veto, nothing heard, a failing safe stop, the desktop adapter without a microphone and with a given clip, the `contextcue-robot` command |

## Latest results

Measured on 2026-12-20 on an Apple M1 Max, Python 3.11.15, Gradio 6.34, Neo4j 5 in Docker, with every extra installed:

| Check | Result |
|---|---|
| `pytest` with Neo4j | **334 passed**, 0 skipped, 65 s |
| `pytest` without Neo4j, without `[mcp]` | 233 passed, 88 skipped |
| Line and branch coverage of `contextcue` | 88% (the voice and robot packages 66–100%; the desktop audio paths need hardware) |
| `ruff check`, `ruff format --check`, `mypy --strict` | clean (45 source files) |
| TypeScript client | 15 passed, 1 skipped (the live-server integration test, which runs when `CONTEXTCUE_URL` is set) |
| README voice quickstart, fresh clone and venv (Python 3.11) | install 32 s; `contextcue-robot` turns with local Whisper: both clips heard correctly, safe stop done, exit 0; `contextcue-ui` answered 200 and a spoken Italian clip came back as a video-call suggestion with an Italian reply |
| Wheel in a fresh Python 3.13 venv with `[ui]` only | `contextcue-robot` and `contextcue-ui` run, on the simulated recogniser, labelled as such |
| Server image (`docker compose build server`) | builds; `POST /v1/decide` with `active_interests` chose `suggest_gardening`, `interest_source: context` |

## By hand

| Check | Result |
|---|---|
| A voice turn in the browser (headless Chrome, test clip `[it] Ha appena chiamato…`) | heard, decided (`suggest_video_call_family`), answered and spoken in Italian; see [the screenshot](assets/voice-turn.png) |
| The same through the page's API with an uploaded WAV | full turn; the upload was deleted at once; the reply audio was deleted between five and six minutes later |
| Local Whisper on all six clips, scripted LLM | all six decided as their typed sentence; silence refused |
| Local Whisper and Ollama `qwen3:4b` | the transcripts were right, but every turn hit the 120 s limit: the model reasons before answering, and neither `reasoning_effort: none` nor `think: false` turned that off on Ollama 0.40. The robot said it took too long and decided nothing |
| Gemini | **not run**: no key was used |
| A real robot | **not run**: the robot is not confirmed |
