# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/). The Python package (`contextcue`) and the TypeScript client (`contextcue-client`) share version numbers.

## [Unreleased]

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
