# Voice and robot readiness: plan

Branch `feature/voice-robot`, from `origin/main` at `8801baa` (PRs #7–#10 merged). Local only: nothing is pushed, merged or published without approval.

## Baseline (measured 2026-12-20)

| Check | Result |
|---|---|
| Clean venv, Python 3.11.15, `pip install -e "packages/contextcue[ui,llm,dev]"` | OK in 73 s (a first attempt failed on a transient DNS error) |
| `pytest`, in-memory | 176 passed, 84 skipped (Neo4j) |
| `pytest` with `CONTEXTCUE_NEO4J_URI` (compose Neo4j) | 259 passed, 1 skipped (`mcp` extra not installed) |
| `ruff check` | clean |
| `mypy` | only `contextcue.mcp` errors, because the `[mcp]` extra is not in this install |
| `contextcue-ui --store memory --offline-demo` | page answers HTTP 200, 13 API endpoints, `/on_load` works |
| `contextcue-agent --store memory demo` | remind_medication, suggest_video_call_family, acknowledge_choice |

## Scope, in order

1. **One full voice turn** in the existing Conversation tab: push to talk → transcribe → `contextcue.ui.session.chat_turn` → speak the reply. The same trace and feedback as typed chat.
2. **Speech providers** behind two small protocols. Local only: faster-whisper for speech-to-text, the OS voice (`say` on macOS, `espeak-ng` on Linux) for text-to-speech. A *simulated* pair, clearly labelled, makes the no-key demo reproducible with the bundled test clips.
3. **Failure handling**: silence, no audio or missing mic, timeout, cancellation, provider failure, LLM unavailable. Typed input always works.
4. **Privacy**: no background recording; Gradio's temporary audio files deleted after each turn; no transcripts kept unless the user saves feedback.
5. **Decision boundary tests**: malformed output, refusal, low battery, robot mistake → apology, Gemini → Ollama fallback, both unavailable.
6. **Interest presets** in the session (nature example), through the engine's interest pathway so the trace shows the effect.
7. **Robot adapter**: protocol (capabilities, state, audio in/out, safe stop) + simulator; supervised listen → decide → speak → stop, with disconnect. No movement.
8. **Docs, quickstart, screenshot, release artifacts.**

## Acceptance tests

- A1: a bundled English clip and an Italian clip each give a full turn offline (simulated STT, scripted LLM): transcript, reply, trace, feedback, reply audio.
- A2: the same clip through local Whisper gives the same strategy (skipped when faster-whisper is not installed).
- A3: silence, empty input, a timeout, a cancel and a provider error each return a clear message and make no decision.
- A4: no audio file or transcript remains on disk after a voice turn, unless feedback is saved.
- A5: no LLM answer can make the robot use a strategy the engine excluded; both providers down gives a safe spoken message.
- A6: the nature preset changes the chosen strategy for the same situation, and the trace shows why.
- A7: the simulated robot runs listen → decide → speak → stop; a disconnect mid-turn stops safely and is reported.
- A8: all existing tests still pass; Python, HTTP, MCP and TypeScript interfaces keep working.

## Outcomes (2026-12-20, simulated only)

- A1 pass: all six clips, English and Italian, in the UI and through its API.
- A2 pass: Whisper `base` heard all six clips and chose the same strategies. A cold offline machine has no model, and that turn ends as `stt_failed`, safely.
- A3 pass: tested in `test_voice.py`.
- A4 pass with one caveat: the upload is deleted at once, but the reply audio sits in Gradio's cache for up to about 5 minutes so the browser can play it. Transcripts are left out of saved experiences unless the user opts in.
- A5 pass: `test_boundary.py`. If both providers are down before the situation is read, there is no decision and a spoken message; after it, the engine's decision is kept. Not covered: the reply wording is not checked against excluded strategies.
- A6 pass: nature turns the video call into gardening, and the trace gives `interest_source: context`.
- A7 pass on the simulator, including a disconnect at connect, listen and speak. On-device: not run, the robot is not confirmed.
- A8 pass: 334 pytest, 15 TypeScript, OpenAPI additive only; CI also fixed (it failed on main since the interface was added).

## Open decisions (waiting for confirmation, not guessed)

- Target robot model, SDK and access → only the simulator and desktop adapters until then.
- Whether Gemini and the deterministic + LLM design are accepted as is.
- Changes to the ontology (Standard class, user-side classes).
- Deadline and hand-in format.
