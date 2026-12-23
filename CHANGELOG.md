# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/). The Python package (`contextcue`) and the TypeScript client (`contextcue-client`) share version numbers.

## [Unreleased]

### Ranking and choice (after the first review)
- The knowledge-based system chooses: the robot always uses the engine's rank 1. The LLM only reads what the user says and writes the reply and the explanation, so every decision can be explained from the trace. `select()` no longer calls the LLM; `choose_and_say()`, `shortlist()`, `AgentConfig.shortlist_size` and `converse(quick=...)` are gone, and a decision takes two LLM calls instead of three. `Selection.chosen_by` is always `"engine"`, `Selection.runner_up` names the second candidate and `Selection.rationale` says why the first came first (`ranking_reason`).
- New ordering keys: after caution severity, a strategy that acts on the event's own activity comes first; then support, which is the number of pathways minus the times the user declined the strategy in a past experience in the same context; then direct emotion links (the user's emotion `MANAGES` it, the robot's emotion `MOTIVATES` it, with no hop); then goals served and id. `RankEntry` gains `past_declines`, `support`, `targets_event_activity` and `direct_emotion_links`; `openapi.json` and the TypeScript types follow. `GraphStore.count_declines()` is new.
- The robot adapts: a strategy the user declines ranks lower the next time, and the explanation says so. `Agent.feedback()` records the time, so the same sentence declined twice counts twice.
- The low-battery demo now picks `suggest_reading`: the memory game used to win only by name, and the seed records that the user declined it (`exp_010`).

### Call page
- `contextcue-call`: a hands-free voice conversation in the browser. Start it once and talk; the robot answers out loud, sentence by sentence, and stops when you talk over it. Voice activity detection runs in the browser with echo cancellation; utterances go over a WebSocket as PCM in memory, never to disk. Typing and the test clips always work. The Gradio interface is mounted at `/console`.
- The page shows only the voice as one moving dark circle that sends out fading rings as it speaks, a call timer, *Mute* and *End call*; captions, typing, test clips, the last decision and feedback, the robot's state and interests for the call, and the providers in use are under Settings.
- Pick the language model per call in **Settings → Model**, or at start with `--llm` and `--model` (`contextcue-call` and `contextcue-ui`). Only providers this computer can use are selectable; keys stay in the environment, and the page never asks for one. The "Offline demo" tag and the privacy line follow the call's model.
- Claude with your Claude Code login (`--llm claude`, models `haiku`, `sonnet`, `opus`): each step runs the installed `claude` command with no tools, settings, MCP servers or saved session, and without any API key in its environment. Claude through the Claude API (`--llm anthropic`, new `[claude]` extra with the `anthropic` SDK).
- Faster with Claude: two `claude` processes per model wait ready (`CONTEXTCUE_CLAUDE_WARM`), each used for one request; in a call, small talk is answered in one request and a decision in two (the choice, still checked against the engine's shortlist, and the reply come back together). A spoken decision went from about 26 s to 8.5–15.5 s to the first word on a loaded machine. A model that does not answer is not asked again in the same turn.
- The call shows more of what happens: rings sink into the circle while you speak, arcs orbit it while Aria thinks, and while she talks rings leave it on each louder syllable, in the colour of the robot's emotion; her words appear as she says them; the mood, a *Why this?* button and the answer time follow the reply; a pill draws your microphone as moving bars. Space mutes; soft tones mark the start and end of a call. The server sends each sentence before its audio and the turn's timing (`sentence`, `timing` messages).
- Small talk is answered in the language the user spoke, also when the robot's own language is set to Italian.
- The Gradio console has the call page's look: white, near-black ink, grey lines, serif headings, flat colours.
- Small talk asks the model for an empty appraisal object, which real models returned unreliably before.
- Natural voices: Kokoro, an open neural voice that runs locally (new `[kokoro]` extra, `contextcue-call --download-voice` once), is the default when installed; Gemini's voice is optional (`--tts gemini`, needs a key and sends the reply text to Google).
- Small talk: `Agent.converse()` answers greetings, thanks and chat with a short reply and no decision (`ChatTurn`); everything else goes through the engine as before. `respond()` is unchanged.
- Replies are written to be spoken: one or two short sentences, warm, formal "Lei" in Italian, no technical words; the explanation is shown, not spoken. The last exchanges are passed along so the wording follows on; the decision does not depend on them.
- What the user declines stays declined for the rest of the call. A pause mid-sentence does not lose the first half: the page sends both parts together.
- The page refuses WebSocket connections from other web pages, and says when a hosted LLM receives what the user says.
- The scripted demo LLM answers greetings, thanks, goodbyes and "how are you" in English and Italian, says when a sentence is outside its script, and matches only the current sentence.

### Voice
- `contextcue.voice`: push-to-talk voice for the interface. Speech is transcribed, then goes through the same `chat_turn` as typed text, so the decision, trace and feedback are identical, and the reply is spoken in the language the user spoke (English or Italian).
- Replaceable providers behind two protocols, all local and free: faster-whisper (new `[voice]` extra), macOS `say`, `espeak-ng`, and a simulated recogniser and voice for a reproducible demo, labelled as simulated. Bundled test clips: the three demo sentences in both languages, and silence.
- Silence, no audio, too-long clips, timeouts, Stop, recogniser and speech failures and an LLM outage end the turn with a short spoken message and no decision.
- Privacy: recordings are deleted as soon as they are read, Gradio's audio cache is cleared after five minutes, and saved experiences leave out what was said aloud unless the user opts in. See [docs/privacy.md](docs/privacy.md).

### Robot adapters
- `contextcue.robot`: an adapter protocol (capabilities, state, audio in and out, safe stop; no movement), a simulator and a desktop adapter, and `supervised_turn`: listen, decide, an operator's approval, speak, and always the safe stop, also after a disconnect. `contextcue-robot` runs such turns. On-device results are pending: the target robot is not confirmed.

### Engine
- `Context.active_interests` (and in what-if changes): the robot's interests to treat as active for one decision, like `robot_states`. Additive: left out, nothing changes. The trace records `interest_source`. `openapi.json` and the TypeScript types gain the optional field; `GraphStore.query_interest_pathway` takes an optional list of interest ids.

### Interface
- Editable interest presets in the Robot profile tab (as in the graph, nature lover, sociable, calm indoors), applied per session through `active_interests`.
- The interests table shows readable English names.

### Agent layer
- When every LLM provider fails after the situation was read, the choice and the reply fall back to the engine instead of failing the turn.
- The scripted demo LLM also recognises transcripts that differ slightly from the demo sentences.

### Docs
- New: [setup and configuration](docs/setup.md), [voice and robot support](docs/voice.md), [demo steps](docs/demo.md), [tests](docs/testing.md), [privacy](docs/privacy.md), [troubleshooting](docs/troubleshooting.md). Release artifacts and deployment in [RELEASING.md](docs/RELEASING.md).

### LLM providers
- `OpenAICompatibleClient` (Groq, OpenRouter, a local Ollama) and `FallbackLLM`, which moves to the next provider when one is busy or out of quota. `llm_from_env` builds the chain from the keys present or from `CONTEXTCUE_LLM`. The trace records which provider answered each call.

### Seed content for the OCC appraisal
- New event `robot_failed_commitment` (actor: robot), which elicits remorse, and new strategy `apologize_and_repair`, which manages the user's anger or annoyance.
- `MOTIVATES` edges so that every emotion the OCC appraisal can produce reaches at least one strategy: remorse, disapproval, fear, terror, sadness, grief, trust, admiration, love, serenity, optimism, anger and annoyance. The seed now has 94 nodes and 228 relationships.

### Interface
- `contextcue.ui` (`[ui]` extra, `contextcue-ui`): a Gradio page with four tabs: conversation through the whole agent, a manual situation with every OCC variable and a comparison with the graph emotion, the robot profile (goal priorities, standards, states, reply language, LLM), and feedback saved as experiences. Labels in English or Italian, switchable on the page.
- The behaviour lives in `ui/session.py`, which does not import Gradio and is tested directly. See [docs/ui.md](docs/ui.md).

### Agent layer
- `contextcue.agent` (`[llm]` extra): an LLM and the OCC model on top of the engine, which the core never imports.
- OCC appraisal with deterministic rules: consequences of events against the robot's goals (joy, distress, hope, fear), consequences for the user (happy-for, pity), actions against the robot's standards (pride, shame, admiration, reproach) and their compounds. Intensity from degree, goal priority and likelihood, mapped to the 32 Plutchik emotions and passed to the engine as the robot's emotion.
- LLM steps with validation, one retry and fallbacks: extraction of the situation from the user's text, choice among the engine's feasible candidates (ties included), and a reply with an explanation grounded in the trace.
- `Agent.feedback` records a finished turn as an Experience.
- Gemini client and a scripted client for tests; `contextcue-agent demo | say`.
- See [docs/agent.md](docs/agent.md).

## [0.1.0] - 2026-12-16

First release.

### Ontology and data
- Robot-centred ontology in Owlready2 with eight classes: Robot, Interest, Goal, Experience, RobotState, Event, Emotion and CommunicationStrategy. Attributes are typed, admissible values sit in OWL `DataOneOf` ranges, and object properties are mapped to Neo4j relationship types. `contextcue export-owl` writes it as OWL.
- Synthetic seed of an assistive robot ("Aria") supporting an older adult: the 32 Plutchik emotions with their structure, 21 strategies (2 maladaptive), 9 event types with OCC-style appraisal, 6 robot states with their limits, and 13 past experiences. No real user data.

### Engine
- `decide(context)` runs three pathway queries (emotion, interest, experience/context), takes their union, filters it and orders it, and returns a typed `Decision` with a structured JSON trace.
- Feasibility: hard exclusion of maladaptive strategies, missing capabilities, complete state limits, declined activities (the right to decline) and avoided preferences; caution flags for partial and significant limits and for disliked preferences.
- A stable, documented ordering replaces the paper's random draw, and an optional veto-only judge hook replaces the LLM judge.
- `explain` (why or why not), `what_if` (two decisions and their diff, no writes), and the enrichment writes `record_experience` and `set_robot_state`.
- Deterministic: the same context on the same graph gives byte-identical canonical JSON, and the Neo4j and in-memory stores agree.

### Interfaces
- Command line: `seed`, `demo`, `decide`, `explain`, `schema`, `export-owl`, `serve`.
- FastAPI server (`[server]` extra) with a committed OpenAPI schema and an optional bearer token.
- MCP server (`[mcp]` extra) with five tools: three read-only, two enrichment writes. No raw graph access.
- TypeScript client `contextcue-client` with no runtime dependencies.
- Docker image for the server, and a compose stack with Neo4j.

### Quality
- 214 pytest tests (ontology, seed, each pathway, feasibility, the decline constraint, determinism, enrichment, server, MCP, packaging) and 15 TypeScript tests. CI covers Python 3.11 to 3.13 with a Neo4j service, the wheel, the TypeScript client and the compose stack.
- Evaluation script measuring query and decision latency on the seeded graph, a 5,940-context constraint sweep, and coverage.

[Unreleased]: https://github.com/Syf-Almjd/ContextCue/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Syf-Almjd/ContextCue/releases/tag/v0.1.0
