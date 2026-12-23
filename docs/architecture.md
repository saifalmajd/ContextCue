# Architecture

ContextCue is a deterministic reasoning layer for a social robot. A caller passes in a structured context, and ContextCue answers with the communication strategy the robot should use and the reasons for it. The context says what happened, how the user seems to feel, and what state the robot is in. Recognising speech or emotion happens before ContextCue, and writing the robot's sentence happens after it. Both stay with the caller.

## Layers

```mermaid
flowchart TB
    subgraph Callers
        PY["Python code"]
        HTTP["HTTP clients<br/>(contextcue-client for TypeScript)"]
        AG["MCP clients<br/>(agents)"]
        USR["A person<br/>(browser, typed or spoken)"]
        BOT["A robot<br/>(simulator today)"]
    end
    subgraph Adapters["Adapters (optional extras)"]
        SRV["contextcue.server<br/>FastAPI, [server]"]
        MCP["contextcue.mcp<br/>5 tools, [mcp]"]
        UI["contextcue.ui<br/>Gradio, [ui]"]
        VOICE["contextcue.voice<br/>speech in/out, [voice]"]
        ROBOT["contextcue.robot<br/>adapters, supervised turn"]
        AGENT["contextcue.agent<br/>OCC appraisal + LLM, [llm]"]
    end
    subgraph Core["Core library: contextcue"]
        ENG["Engine<br/>decide · explain · what_if<br/>record_experience · set_robot_state"]
        FEAS["feasibility<br/>exclude / caution rules"]
        MOD["models<br/>Context, Decision, Trace"]
        ONT["ontology<br/>Owlready2 TBox + validation"]
        SEED["seed<br/>synthetic individuals"]
        STORE["GraphStore protocol"]
    end
    MEM[("MemoryStore<br/>in process")]
    NEO[("Neo4jStore<br/>Cypher")]
    DB[("Neo4j")]

    PY --> ENG
    HTTP --> SRV --> ENG
    AG --> MCP --> ENG
    USR --> UI --> AGENT --> ENG
    UI --> VOICE
    BOT --> ROBOT --> VOICE
    ROBOT --> UI
    ENG --> FEAS
    ENG --> MOD
    ENG --> STORE
    STORE --> MEM
    STORE --> NEO --> DB
    SEED --> ONT -->|"GraphDocument"| STORE
```

Dependencies point one way. The server, the MCP wrapper, the agent layer, the interface, voice and the robot adapters import the core, and the core imports none of them. It also imports no web framework, no HTTP or LLM client, no clock and no random module. `tests/test_package.py` checks this by reading the import statements of every core module.

## From seed to graph

1. `seed.py` describes the synthetic individuals as plain data: one robot, "Aria", supporting an older adult.
2. `ontology.build_ontology()` creates the TBox in a fresh Owlready2 `World`: eight classes, class-qualified data properties, and object properties with domain and range. Enumerated attributes get a `DataOneOf` range.
3. `ontology.assert_dataset()` validates every individual and every relationship. It reads the admissible values back from those OWL ranges, so the ontology is the authority. It then asserts the individuals.
4. `ontology.extract_graph()` reads the individuals back as a sorted `GraphDocument`.
5. A store loads that document. `Neo4jStore.load()` tags every node with the shared label `ContextCue`, so a reset never touches other data. It also refuses to overwrite existing data without `reset=True`.

`contextcue export-owl --with-seed` writes the same ontology as an OWL file, which you can open in Protégé.

## One decision

```mermaid
sequenceDiagram
    participant C as Caller
    participant E as Engine
    participant S as GraphStore
    C->>E: decide(context)
    E->>S: snapshot() (one read transaction)
    E->>S: get_robot, get_event, get_emotion, emotion_family
    Note over E: resolve robot emotion (ELICITS, OCC appraisal),<br/>active states, declined activities
    par three pathway queries
        E->>S: (i) emotion: MANAGES / MOTIVATES
        E->>S: (ii) interest: HAS_INTEREST → TRIGGERS
        E->>S: (iii) experience: HAS_EXPERIENCE{context, accepted} → USED_STRATEGY
    end
    E->>S: get_strategies(union), query_limits(states, union)
    Note over E: feasibility rules → excluded / caution / feasible<br/>stable ordering → rank<br/>optional judge (veto only)
    E-->>C: Decision {status, chosen, caution_flags, alternatives, summary, trace}
```

1. **Resolve.** Each id must exist in the graph. An unknown id raises `UnknownEntityError`, so the engine never guesses. The robot's emotion comes from the context when the caller gives one. Otherwise it is the emotion the event `ELICITS` (an OCC-style appraisal). The active states come from the context when given, and from the robot's `IN_STATE` edges otherwise. The declined activities are `context.declined_activities`, plus the event's `target_activity` when the event is `user_declines_activity`.
2. **The three pathways.** They are independent queries, and each hit keeps its graph path.
   - **(i) Emotion.** Strategies that `MANAGE` the user's emotion, and strategies the robot's emotion `MOTIVATES`. Both also reach one hop: an intensity variant leads to its basic emotion (`INTENSITY_OF`), and a dyad to its components (`COMPOSED_OF`). Grief therefore also finds the strategies for sadness.
   - **(ii) Interest.** The robot's active interests, own or inherited from the user, `TRIGGER` aligned activity strategies.
   - **(iii) Experience.** Strategies used in past experiences of the same context whose outcome was `accepted`.
3. **Union.** One candidate per strategy, carrying all of its hits.
4. **Feasibility.** Rules run in a fixed order and every firing is recorded:

   | Rule | Effect |
   |---|---|
   | `maladaptive` (strategy type) | exclude |
   | `missing_capability` (robot lacks one the strategy requires) | exclude |
   | `state_limit` level `complete` | exclude |
   | `state_limit` level `significant` / `partial` | caution (severity 2 / 1) |
   | `right_to_decline` (strategy targets a declined activity) | exclude |
   | `user_preference` `avoid` / `dislike` (activity or strategy kind) | exclude / caution (severity 1) |

5. **Ordering.** This replaces the paper's random draw. The feasible and cautioned candidates are sorted by:
   1. highest caution severity, ascending;
   2. whether the strategy acts on the activity the event is about (`target_activity`), first;
   3. support, descending: the number of distinct pathways that proposed the strategy, minus the times the user declined it in a past Experience in the same context (`count_declines`);
   4. direct emotion links, descending (0 to 2): the user's emotion `MANAGES` the strategy and the robot's emotion `MOTIVATES` it, with no intensity or dyad hop;
   5. number of the event's goals (`CONCERNS`) that the strategy `SERVES`, descending;
   6. strategy id, ascending.

   Rank 1 is chosen. Each key is recorded per candidate in `trace.ordering.ranked`.
6. **Judge (optional, caller side).** `decide(context, judge=fn)` passes the ranked candidates to `fn` one at a time, and the first one approved is chosen. A judge can only veto, never add candidates, so safety stays in the symbolic layer. Its verdicts go into `trace.judge`.
7. **No candidate.** If every candidate is excluded, the status is `no_feasible_strategy` and `chosen` is `null`. If a judge vetoes them all, the status is `all_vetoed`.

## Determinism

- The core has no clock, no randomness, no global mutable state, and no network access apart from the store's own connection.
- Every list a store returns is sorted, and the engine sorts again.
- Inputs are normalised: `robot_states`, `declined_activities` and `user_preferences` are de-duplicated and sorted, so inputs that differ only in list order give identical output.
- `Decision.to_json()` is canonical JSON with sorted keys and no extra whitespace.
- All reads of one decision run inside one Neo4j read transaction (`store.snapshot()`), so they see a single state of the graph even while someone writes.
- Tests check all of this. The same input twice gives byte-identical JSON, so does a fresh store, and so does a permuted input. The Neo4j and in-memory stores return byte-identical decisions for the same contexts.

The determinism guarantee covers decisions made without a judge, or with a deterministic judge.

## Enrichment

- `record_experience` archives a finished interaction as an `Experience` node, linked to its event and to the strategy used. This is the paper's Situation → Experience transition. Without a caller-supplied id, the id is a hash of the content, so the same record twice is a no-op. An experience with outcome `accepted` feeds the experience pathway from then on.
- `set_robot_state` replaces the robot's `IN_STATE` edges. Later decisions that give no `robot_states` use the new state.
- `what_if(context, changes)` decides for both contexts, returns the two decisions and their difference, and writes nothing.

Both writes check every id first, so a bad request never leaves a half-written graph.

## Concurrency

The server runs requests on a thread pool. `Neo4jStore` keeps one read transaction per thread for a decision. `MemoryStore` holds a re-entrant lock during each decision and each write.

## Security posture

- The compose stack binds every port to 127.0.0.1, and Neo4j runs without authentication so that no secret appears in code or docs. Do not expose it.
- With `CONTEXTCUE_API_TOKEN` set, the server requires `Authorization: Bearer <token>` on every `/v1` route.
- The MCP wrapper exposes five tools and no raw graph access. The HTTP API has no query endpoint either.
- Cypher is parameterised. The only identifiers formatted into queries are labels and relationship types, and those are checked against the ontology first.
