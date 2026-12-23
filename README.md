# ContextCue

**A deterministic, explainable decision engine that lets a social robot choose how to respond, from the situation, the user's emotion and the robot's own state.**

[![CI](https://github.com/Syf-Almjd/ContextCue/actions/workflows/ci.yml/badge.svg)](https://github.com/Syf-Almjd/ContextCue/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

ContextCue builds on the framework in *An Ontology-Grounded Knowledge Graph Framework for Personalized and Explainable Emotional Support in Conversational Systems* (Miccoli, Carlucci, De Carolis, Palestra and Ferilli, AIxIA 2026). The paper models a **user** and their coping strategies. ContextCue turns the model around to the **robot**: an assistive robot supporting an older adult picks a *communication strategy* from its goals, interests, past experiences, artificial emotion and operational state. It respects the user's preferences, safety and **right to decline**.

You give it a structured context and it returns a typed decision:

- which strategy to use;
- caution flags to surface;
- every alternative it considered, with the reason each was ranked lower or excluded;
- a JSON trace of the graph nodes, relationships and query results that produced the choice.

ContextCue does **not** understand language and does **not** write the robot's reply: callers do both. The core has no LLM, no network calls apart from its own Neo4j connection, no randomness and no hidden state. The same context on the same graph always gives the same bytes.

<p align="center"><img src="docs/assets/pipeline.svg" alt="Context → three parallel graph queries (emotion, interest, experience) → union → feasibility filter → stable ordering → decision with trace" width="900"></p>

## Contents

- [What you get](#what-you-get)
- [Talk to it (no Docker, no key)](#talk-to-it-no-docker-no-key)
- [Quickstart (five minutes)](#quickstart-five-minutes)
- [Architecture](#architecture)
- [How a decision is made](#how-a-decision-is-made)
- [Usage](#usage): [Python](#python), [HTTP](#http), [MCP](#mcp), [TypeScript](#typescript)
- [Agent layer](#agent-layer-occ-and-llm), [interface](#interface), [voice and robot](#voice-and-robot)
- [Deviations from the paper](#deviations-from-the-paper)
- [Evaluation](#evaluation)
- [Limitations](#limitations)
- [Project structure](#project-structure)
- [Development](#development)

## What you get

| Piece | Where | What it is |
|---|---|---|
| `contextcue` (PyPI) | [`packages/contextcue`](packages/contextcue) | Typed Python library: Owlready2 ontology, synthetic seed, Neo4j and in-memory stores, the engine, the CLI |
| `contextcue[server]` | [`contextcue.server`](packages/contextcue/src/contextcue/server/app.py) | FastAPI server with an [OpenAPI schema](packages/contextcue/openapi.json) |
| `contextcue[mcp]` | [`contextcue.mcp`](packages/contextcue/src/contextcue/mcp/server.py) | Least-privilege MCP server: three read-only tools and the two enrichment writes |
| `contextcue-client` (npm) | [`packages/contextcue-js`](packages/contextcue-js) | TypeScript client for the HTTP API, no runtime dependencies |
| `contextcue[ui]`, `[voice]` | [`contextcue.ui`](packages/contextcue/src/contextcue/ui), [`contextcue.voice`](packages/contextcue/src/contextcue/voice) | Gradio interface in English and Italian, with push-to-talk voice; local Whisper with `[voice]` |
| Call page | [`contextcue.call`](packages/contextcue/src/contextcue/call) | `contextcue-call`: a hands-free voice conversation in the browser, with a natural local voice (`[kokoro]`) |
| Robot adapters | [`contextcue.robot`](packages/contextcue/src/contextcue/robot) | Adapter protocol, simulator, desktop adapter, and the supervised `contextcue-robot` runner |
| Docker | [`Dockerfile`](packages/contextcue/Dockerfile), [`docker-compose.yml`](docker-compose.yml) | Server image and a local stack of Neo4j plus the server |
| Docs | [`docs/`](docs) | [Architecture](docs/architecture.md), [ontology](docs/ontology.md), [Python API](docs/api-python.md), [HTTP API](docs/api-http.md), [MCP](docs/mcp.md), [evaluation](docs/evaluation.md), [setup](docs/setup.md), [voice and robot](docs/voice.md), [demo](docs/demo.md), [tests](docs/testing.md), [privacy](docs/privacy.md), [troubleshooting](docs/troubleshooting.md) |

## Talk to it (no Docker, no key)

A hands-free conversation in the browser, in English or Italian, on any computer with Python 3.11 or later:

```bash
git clone https://github.com/Syf-Almjd/ContextCue.git
cd ContextCue
python3 -m venv .venv && . .venv/bin/activate
pip install -e "packages/contextcue[ui,llm,voice,kokoro]"
contextcue-call --download-voice                  # the natural local voice, once (350 MB)
contextcue-call --store memory --offline-demo     # open http://127.0.0.1:7870/ and press Start call
```

Speak, and the robot answers out loud, sentence by sentence; talk over it and it stops to listen. Small talk gets a short, warm reply and decides nothing; a real situation goes through the engine. The screen shows only the voice (a dark circle that moves as you and the robot speak), a timer, *Mute* and *End call*; everything else is under **Settings**: captions, typing, test clips (no microphone needed), the last reply with what was decided and ruled out, feedback, the robot's state and interests for this call, and which providers are in use. The Gradio console, with every trace, is at `/console`.

`--offline-demo` uses a scripted LLM, labelled on the page: it knows the three demo situations and a few small-talk lines. For an open conversation, pick a real model in **Settings → Model**, or at start: `--llm claude --model sonnet` uses your Claude Code login, and `--llm anthropic`, `gemini`, `groq`, `openrouter` or `ollama` use a key or a local model ([choosing the model](docs/voice.md#choosing-the-language-model)). Whisper downloads its model (about 140 MB) on first use; after the two downloads, nothing goes online. The walkthrough is in [docs/demo.md](docs/demo.md), and how the call works in [docs/voice.md](docs/voice.md).

<p align="center"><img src="docs/assets/call.png" alt="The call page while the robot speaks: rings in the colour of its emotion, its words appearing as it says them, its mood, Why this?, the answer time, and the microphone pill" width="900"></p>

```mermaid
flowchart LR
    MIC["Microphone<br/>(browser or robot)"] --> VAD["Turn-taking<br/>speech start · pause · interrupt"]
    VAD --> STT["Speech to text<br/>Whisper (local)"]
    TYPE["Typed text"] --> CONV
    STT --> CONV{"Small talk?"}
    CONV -- yes --> CHAT["Short reply<br/>no decision"]
    CONV -- no --> ENG["Engine filters, ranks<br/>and chooses rank 1"]
    ENG --> LLM2["LLM phrases<br/>the reply"]
    CHAT --> TTS["Text to speech, sentence by sentence<br/>Kokoro (local) · Gemini · say"]
    LLM2 --> TTS
    TTS --> OUT["Browser audio<br/>or robot speaker"]
    OUT --> STOP["Safe stop<br/>(robot turn)"]
```

The same turn without a browser, for a robot (simulated, no network):

```bash
contextcue-robot --offline-demo --stt simulated --yes --sample pill_it --sample gardening_en --states low_battery
```

## Quickstart (five minutes)

You need Docker. For the library and the tests you also need Python 3.11 or later.

```bash
git clone https://github.com/Syf-Almjd/ContextCue.git
cd ContextCue

# 1. Start Neo4j and the ContextCue server (both on 127.0.0.1 only; Neo4j needs no password)
docker compose up -d --build --wait

# 2. Load the synthetic seed: an assistive robot, "Aria", supporting an older adult
docker compose exec server contextcue seed

# 3. Run the three demo scenarios: decisions and full traces
docker compose exec server contextcue demo

# 4. Ask over HTTP
curl -s -X POST http://127.0.0.1:8000/v1/decide -H 'content-type: application/json' \
  -d '{"robot_id":"aria","event":{"type":"user_requests_help"},"user_emotion":"sadness"}' \
  | python3 -m json.tool | head -20
```

The interactive API docs are at <http://127.0.0.1:8000/docs>, and the Neo4j browser is at <http://127.0.0.1:7474>. Neo4j has no login here; try `MATCH (n:ContextCue) RETURN n`.

**Run the tests:**

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e "packages/contextcue[server,mcp,ui,dev]"
cd packages/contextcue
pytest                                                   # in-memory store only
CONTEXTCUE_NEO4J_URI=bolt://127.0.0.1:7687 pytest        # plus every Neo4j test
cd ../contextcue-js && npm ci && npm test                # TypeScript client
```

**No Docker?** The library runs on its in-memory store: `pip install contextcue`, then `contextcue demo --store memory`.

### The three demo scenarios

```text
1. The user is sad and asks for help
  chosen   : guide_step_by_step (help_offer) - Guide the user through the task one step at a time, so they do it themselves.
  summary  : Chose guide_step_by_step (rank 1 of 11 feasible, 2 excluded): proposed by the emotion and
             experience pathways; serves the event's goals: goal_autonomy, goal_well_being; no cautions.
2. The user declines an activity, and the robot respects it
  chosen   : acknowledge_choice (acknowledgement) - Acknowledge the user's decision without pressure, and leave the door open.
    suggest_gardening   excluded  right_to_decline: the user declined gardening; the robot does not push it again
    insist_on_activity  excluded  maladaptive: maladaptive strategies are kept for why-not explanations and never chosen
3. The user is bored while the robot's battery is low
  chosen   : suggest_reading (suggestion) - Suggest reading the newspaper together on the display.
    suggest_walk        excluded  state_limit: robot state low_battery limits this strategy (complete)
    suggest_music       caution   state_limit: robot state low_battery limits this strategy (partial)
    #3 suggest_memory_game  as many pathways as reading, but the user declined it before (exp_010)
  what if robot_states changed: suggest_reading -> suggest_walk
```

Each scenario also prints:

- the resolved context: the event, the user's emotion, and the robot's emotion derived by OCC appraisal;
- every pathway query result with its graph path, such as `(Event:user_requests_help)-[ELICITS]->(Emotion:apprehension) (Emotion:apprehension)-[MOTIVATES]->(CommunicationStrategy:guide_step_by_step)`;
- the feasibility verdict of every candidate;
- the ranking.

## Architecture

```mermaid
flowchart LR
    subgraph Callers
        PY["Python"]
        TS["TypeScript<br/>contextcue-client"]
        AG["MCP clients"]
    end
    SRV["FastAPI server<br/>[server] extra"]
    MCP["MCP server<br/>[mcp] extra"]
    subgraph Core["contextcue (core: no LLM, no network, no randomness)"]
        ENG["Engine<br/>decide · explain · what_if<br/>record_experience · set_robot_state"]
        ONT["Owlready2 ontology<br/>+ synthetic seed"]
        ST["GraphStore interface"]
    end
    NEO[("Neo4j")]
    MEM[("In-memory store")]

    PY --> ENG
    TS -->|HTTP| SRV --> ENG
    AG -->|stdio| MCP --> ENG
    ENG --> ST
    ONT -->|validated graph| ST
    ST --> NEO
    ST --> MEM
```

- **Ontology.** Owlready2 defines eight robot-centred classes: Robot, Interest, Goal, Experience, RobotState, Event, Emotion and CommunicationStrategy. Their attributes are typed, and the admissible values sit in OWL `DataOneOf` ranges. The seed is validated against those ranges before it reaches the graph. See [docs/ontology.md](docs/ontology.md).
- **Storage behind an interface.** Callers never touch Neo4j. `Neo4jStore` runs one Cypher query per pathway inside one read transaction per decision. `MemoryStore` answers the same queries in process, and a parity test checks that both give byte-identical decisions.
- **The core never imports the server or the MCP wrapper.** A test checks this.

The details are in [docs/architecture.md](docs/architecture.md).

## How a decision is made

1. **Resolve** the context against the graph. An unknown id is an error, never a guess. The robot's own emotion is derived from the event by OCC-style appraisal (`Event -ELICITS-> Emotion`), unless the caller gives one. The robot's state comes from the context, or from the graph when the context leaves it out.
2. **Three parallel graph queries**, adapted from the paper's user-side pathways to the robot:
   - **(i) emotion-based:** strategies that `MANAGE` the user's detected emotion, and strategies the robot's emotion `MOTIVATES`. Both also reach one Plutchik hop: grief reaches sadness, and remorse reaches sadness and disgust.
   - **(ii) interest-based:** the robot's active interests, its own and those inherited from the user, `TRIGGER` aligned activities.
   - **(iii) experience/context-based:** strategies that were `accepted` in past experiences of the same context.
3. **Union**, then **feasibility**:
   - **hard-exclude** maladaptive strategies, strategies needing a capability the robot lacks, strategies a robot state `LIMITS` completely, strategies pushing an activity the user **declined**, and strategies the user's preferences say to avoid;
   - **caution-flag** strategies with partial or significant limits, or that the user dislikes.
4. **Stable ordering** in place of the paper's random draw: fewest cautions, then strategies that act on the event's own activity, then most support (supporting pathways minus the times the user declined the strategy in the same context), then the most direct links to the user's and the robot's emotions, then most of the event's goals served, then id. Rank 1 is chosen, so the decision stays in the knowledge-based system, and the robot adapts as the user declines suggestions.
5. **Decision**: the chosen strategy, its caution flags, all alternatives with their reasons, a one-line summary, and the trace. If nothing is feasible, the status is `no_feasible_strategy` and nothing is chosen.

## Usage

### Python

```python
from contextcue import Engine, Neo4jStore, MemoryStore

engine = Engine(Neo4jStore.from_env())        # or Engine(MemoryStore.from_seed())

decision = engine.decide({
    "robot_id": "aria",
    "event": {"type": "user_declines_activity", "target_activity": "gardening"},
    "user_emotion": "annoyance",
})
decision.chosen.id          # 'acknowledge_choice'
decision.caution_flags      # []
decision.trace.pathways     # every query hit with its graph path
decision.to_json()          # canonical JSON: same input, same bytes

engine.explain(ctx, "suggest_gardening").summary
# 'suggest_gardening was proposed by the interest and experience pathway(s) but excluded:
#  the user declined gardening; the robot does not push it again.'

engine.what_if(ctx, {"robot_states": ["low_battery"]}).diff      # what would you do if...

engine.record_experience({"robot_id": "aria", "event_type": "user_requests_help",
                          "strategy_id": "offer_help", "outcome": "accepted",
                          "emotional_load": "positive", "description": "Fetched the glasses."})
engine.set_robot_state({"robot_id": "aria", "states": ["low_battery"]})
```

The full reference is in [docs/api-python.md](docs/api-python.md). It covers the context fields, the decision model, errors, the optional judge hook, and the CLI (`contextcue seed | demo | decide | explain | schema | export-owl | serve`).

### HTTP

```bash
contextcue serve      # or: docker compose up -d
```

| Route | |
|---|---|
| `POST /v1/decide` | context → decision |
| `POST /v1/explain` | context and strategy → why or why not |
| `POST /v1/what-if` | context and changes → both decisions and their diff |
| `POST /v1/experiences` | record an experience (201 created, 200 already there) |
| `PUT /v1/robots/{id}/state` | replace the robot's states |
| `GET /v1/robots/{id}`, `GET /v1/schema`, `GET /health` | |

Unknown ids answer 404 with the entity named; out-of-domain values answer 422. To require a bearer token, set `CONTEXTCUE_API_TOKEN`. See [docs/api-http.md](docs/api-http.md).

### MCP

```json
{ "mcpServers": { "contextcue": { "command": "contextcue-mcp",
    "env": { "CONTEXTCUE_NEO4J_URI": "bolt://127.0.0.1:7687" } } } }
```

There are five tools:

- **read-only:** `decide`, `explain`, `what_if`;
- **writes:** `record_experience`, `update_robot_state`.

There is no raw graph access, no query tool and no admin tool. See [docs/mcp.md](docs/mcp.md).

### TypeScript

```ts
import { ContextCueClient } from "contextcue-client";

const cc = new ContextCueClient({ baseUrl: "http://127.0.0.1:8000" });
const d = await cc.decide({ robot_id: "aria", event: { type: "user_requests_help" }, user_emotion: "sadness" });
console.log(d.chosen?.id, d.caution_flags);
```

See [packages/contextcue-js/README.md](packages/contextcue-js/README.md).

## Agent layer (OCC and LLM)

The optional `contextcue.agent` package (`pip install "contextcue[llm]"`) puts a language layer around the engine. An LLM reads the situation from what the user says. Deterministic OCC rules appraise it to get the robot's emotion. The engine decides: the robot uses its first-ranked feasible strategy. The LLM then writes the reply, with an explanation grounded in the trace. The LLM never chooses, so every decision can be explained from the graph. Try `contextcue-agent --store memory demo`; the details are in [docs/agent.md](docs/agent.md).

## Interface

`pip install "contextcue[ui]"` and `contextcue-ui --store memory` open a Gradio page with four tabs:

- a conversation through the agent;
- a manual situation where you set the OCC variables yourself and compare the result with the graph emotion;
- the robot profile;
- feedback saved as experiences.

Every result shows its trace. The labels switch between English and Italian. With `--offline-demo` it runs without an API key. The Robot profile tab has editable interest presets (nature lover, sociable, calm indoors) that change what the robot proposes for the rest of the session. Details in [docs/ui.md](docs/ui.md).

## Voice and robot

`contextcue-call` is a hands-free conversation (see [Talk to it](#talk-to-it-no-docker-no-key)). The Gradio conversation tab also takes speech, push to talk. A recording is transcribed, goes through exactly the same turn as typed text, and the reply is spoken back in the language the user spoke. Silence, a missing microphone, a timeout, the Stop button or a failing provider end the turn with a short message and no decision. Recordings are deleted as soon as they are read. See [docs/voice.md](docs/voice.md) and [docs/privacy.md](docs/privacy.md).

For a robot, `contextcue.robot` defines a small adapter: capabilities, state, audio in and out, and a safe stop. There is no movement call. `contextcue-robot` runs supervised turns (listen, decide, the operator approves, speak, stop) on the simulator or on this computer's speaker. A real robot's adapter is added once the robot and its SDK are confirmed; nothing here has run on a robot yet.

## Deviations from the paper

| Paper | ContextCue | Why |
|---|---|---|
| User-centred model (Person, Situation, Symptom, Condition, ...) | Robot-centred model (Robot, Goal, Interest, Experience, RobotState, Event, Emotion, CommunicationStrategy) | A social robot reasons about its own goals and state, so the robot is the anchor |
| Symptoms `reducesResourcesFor` coping strategies | Robot states `LIMITS` communication strategies, plus the robot's capabilities | The robot's own operational state is the feasibility constraint (secondary appraisal from the robot's side) |
| **Uniform random draw** among filtered candidates | **Stable, documented ordering:** fewest cautions, the event's own activity, most support (pathways minus past declines), most direct emotion links, most event goals served, then id | The engine must be deterministic: the same context and graph always give the same decision. Variety comes from experience instead: a strategy the user declines ranks lower next time |
| **LLM-as-a-Judge** validates the strategy before generation | **Optional caller-side judge hook**, veto-only, never a core dependency | No LLM in the core. A caller can still add a judge, which can only veto ranked candidates, never add one |
| LLM extracts emotions and situations from free text, and generates the reply | Not included: callers pass a structured context and write the reply | ContextCue is the deterministic reasoning layer only |
| Emotion = the user's affective state | Both the user's detected emotion (`MANAGES`) and the robot's artificial emotion from OCC-style appraisal of the event (`ELICITS`, then `MOTIVATES`) | A social robot has its own affective state, and selection also needs the user's detected emotion |
| Active Situation node, archived as Experience | The context is the active situation; `record_experience` archives it | Same state transition, without storing transient situations |

The reasoning behind each of these choices is in [docs/design.md](docs/design.md).

## Evaluation

The numbers below were measured with [`scripts/measure.py`](scripts/measure.py) on the seeded graph as it was then: 92 nodes and 202 relationships (94 and 228 since the OCC content of the agent layer was added), Neo4j 5.26 in Docker, an Apple M1 Max, Python 3.11. Full tables are in [docs/evaluation.md](docs/evaluation.md).

| Measure | Result |
|---|---|
| Single pathway query on Neo4j, p50 / p95 | emotion 2.22 / 3.41 ms, interest 1.63 / 2.14 ms, experience 2.06 / 3.52 ms |
| `decide()` end to end on Neo4j, p50 (three scenarios) | 15.49 to 22.44 ms (about ten queries in one read transaction) |
| `decide()` on the in-memory store, p50 | 0.29 to 0.39 ms |
| HTTP `POST /v1/decide` (Docker), p50 / p95 | 15.5 / 41.03 ms |
| Constraint sweep: 5,940 contexts (all events × 10 emotions × state sets × declined sets) | **0** hard-constraint violations in the chosen strategy |
| Determinism | byte-identical decisions across repeated calls, fresh stores, permuted input lists, and Neo4j versus in-memory |
| Test suite | 421 pytest tests with Neo4j and every extra, 15 TypeScript tests; **92%** line and branch coverage of the `contextcue` package, including the voice and robot code. The Gradio layout file is left out of the total; its logic is tested through `ui/session.py` (see [docs/testing.md](docs/testing.md)) |

The paper reports graph queries below 20 ms. Each ContextCue query is well under that; a whole decision issues about ten of them. These are correctness and latency checks on synthetic data. They say nothing about whether the chosen strategies help real people. See the limitations below.

## Limitations

- **Synthetic, hand-built knowledge.** The seed (22 strategies, 10 events, 6 states, 13 experiences) is illustrative. Its links, such as which emotion an event elicits or which strategy manages which emotion, are our modelling choices, not validated clinical or HRI knowledge.
- **No user study.** Like the paper, the evaluation checks correctness and constraint adherence, not appropriateness, empathy or trust. Nothing here has been tried with older adults, and real deployment would need ethics review and consent.
- **The OCC appraisal is a lookup table.** `ELICITS` maps each event type to one robot emotion. ContextCue does not compute desirability, praiseworthiness or likelihood, and it uses Plutchik's labels rather than OCC's 22 emotion types.
- **The ordering is one defensible choice.** It is deterministic and documented, not learned or validated, and ties fall back to the strategy id.
- **Simple similarity and scope.** "Similar context" means the same context category. Declines last for the interaction the caller describes, and a past declined experience is not a lifelong ban. User preferences come with each request and are not stored in the graph.
- **Single robot, single user, local only.** There is no multi-tenant isolation. The compose stack runs Neo4j without authentication on 127.0.0.1, which is fine for a laptop and wrong for a network.
- **The language layer is optional and outside the core.** The engine itself neither reads language nor writes replies; the agent layer does both with an LLM. The reply text is not checked against the excluded strategies, only the choice is.
- **Voice is tested on clean clips.** The bundled clips are synthetic speech. Real voices, accents, noise and older users' speech are untested, and local Whisper on a CPU takes a few seconds per turn.
- **No robot yet.** Robot support is the simulator and the desktop adapter. No on-device test has been run.

## Project structure

```text
ContextCue/
├── packages/
│   ├── contextcue/                 # Python package (PyPI: contextcue)
│   │   ├── src/contextcue/
│   │   │   ├── vocabulary.py       # admissible values
│   │   │   ├── ontology.py         # Owlready2 TBox, validation, OWL export
│   │   │   ├── seed.py             # synthetic individuals
│   │   │   ├── graph.py            # GraphDocument
│   │   │   ├── store/              # GraphStore protocol, MemoryStore, Neo4jStore
│   │   │   ├── engine.py           # decide, explain, what_if
│   │   │   ├── feasibility.py      # exclusion and caution rules
│   │   │   ├── enrichment.py       # record_experience, set_robot_state
│   │   │   ├── models.py           # Context, Decision, Trace
│   │   │   ├── demo.py, cli.py
│   │   │   ├── server/             # FastAPI ([server] extra)
│   │   │   ├── mcp/                # MCP ([mcp] extra)
│   │   │   ├── agent/              # OCC and LLM layer ([llm] extra)
│   │   │   ├── ui/                 # Gradio interface ([ui] extra)
│   │   │   ├── voice/              # speech in and out, test clips
│   │   │   ├── call/               # the hands-free call page
│   │   │   └── robot/              # robot adapters, supervised turn
│   │   ├── tests/                  # pytest
│   │   ├── openapi.json
│   │   └── Dockerfile
│   └── contextcue-js/              # TypeScript client (npm: contextcue-client)
├── docs/                           # architecture, design decisions, ontology, API references, evaluation
├── scripts/measure.py              # evaluation
├── docker-compose.yml
└── CHANGELOG.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, LICENSE
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). In short:

- run `ruff check`, `ruff format --check`, `mypy` and `pytest` in `packages/contextcue`, with `CONTEXTCUE_NEO4J_URI` set so the Neo4j tests run too;
- run `npm test` in `packages/contextcue-js`;
- after any API change, regenerate `openapi.json` with `python packages/contextcue/scripts/export_openapi.py`.

The release steps are in [docs/RELEASING.md](docs/RELEASING.md).

## Sources and credits

- M. G. Miccoli, M. Carlucci, B. De Carolis, G. Palestra, S. Ferilli. *An Ontology-Grounded Knowledge Graph Framework for Personalized and Explainable Emotional Support in Conversational Systems.* AIxIA 2026.
- R. Plutchik. *The Nature of Emotions.* American Scientist 89(4), 2001.
- A. Ortony, G. L. Clore, A. Collins. *The Cognitive Structure of Emotions.* Cambridge University Press, 1988.

**Authors:** Saifalmajd M H Almassri and Tommaso Valenzano.

## License

[MIT](LICENSE)
