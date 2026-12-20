# Python API

```bash
pip install contextcue              # library: Owlready2, Neo4j driver, pydantic
pip install "contextcue[server]"    # + FastAPI server
pip install "contextcue[mcp]"       # + MCP server
```

Everything public is importable from `contextcue`. The package ships type information (`py.typed`) and type-checks under `mypy --strict`.

## Quick use

```python
from contextcue import decide

decision = decide({
    "robot_id": "aria",
    "event": {"type": "user_requests_help"},
    "user_emotion": "sadness",
})
print(decision.chosen.id)   # guide_step_by_step
print(decision.summary)
print(decision.to_json())   # canonical JSON, byte-identical for the same input
```

Without a `store`, `decide` uses a fresh in-memory copy of the synthetic seed.

## Engine

```python
from contextcue import Engine, MemoryStore, Neo4jStore

engine = Engine(MemoryStore.from_seed())          # in process
engine = Engine(Neo4jStore("bolt://127.0.0.1:7687"))  # or Neo4jStore.from_env()
```

| Method | Returns | Writes |
|---|---|---|
| `decide(context, *, judge=None)` | `Decision` | no |
| `explain(context, strategy_id)` | `Explanation` | no |
| `what_if(context, changes)` | `WhatIf` | no |
| `record_experience(experience)` | `ExperienceRecorded` | adds one Experience |
| `set_robot_state(update)` | `RobotStateResult` | replaces `IN_STATE` |

Every method accepts either the pydantic model or a plain dict.

### Errors

- `pydantic.ValidationError`: the input does not fit the schema, for example an activity or context outside its admissible values, a malformed id, or an unknown field.
- `contextcue.UnknownEntityError`: an id is not in the graph. It has `.label` (such as `"Emotion"`) and `.ident`.
- `contextcue.StoreNotEmptyError`: `store.load(doc)` was called over existing data without `reset=True`.

## Context

| Field | Type | Notes |
|---|---|---|
| `robot_id` | `str` | a Robot id |
| `event.type` | `str` | an Event id, e.g. `user_requests_help` |
| `event.context` | `EventContext \| None` | defaults to the event's `default_context` |
| `event.target_activity` | `Activity \| None` | e.g. the activity the user declined |
| `user_emotion` | `str \| None` | one of the 32 Plutchik emotions |
| `robot_emotion` | `str \| None` | override; by default the event's `ELICITS` emotion |
| `robot_states` | `list[str] \| None` | override; by default the robot's stored states |
| `active_interests` | `list[str] \| None` | override; by default the robot's interests whose `active` flag is set. Given, exactly these interests feed the interest pathway, and the trace says `interest_source: context` |
| `declined_activities` | `list[Activity]` | right to decline, for this interaction |
| `user_preferences` | `list[UserPreference]` | `{activity \| strategy_kind, strength: avoid \| dislike}` |

Lists are de-duplicated and sorted on construction.

## Decision

| Field | Meaning |
|---|---|
| `status` | `selected`, `no_feasible_strategy` or `all_vetoed` |
| `chosen` | the `Candidate` at rank 1, or `None` |
| `caution_flags` | the chosen strategy's cautions; surface them to the user |
| `robot_emotion` | the robot's resolved emotion and where it came from |
| `alternatives` | every other candidate: ranked ones first, then the excluded ones, each with its reasons |
| `summary` | one deterministic sentence for logs; not a reply for the user |
| `trace` | `inputs`, `resolved`, `pathways` (each hit with its graph path), `union`, `feasibility`, `ordering`, `judge` |

A `Candidate` has `id`, `name`, `description`, `kind`, `focus`, `type`, `target_activity`, `verdict` (`feasible`, `caution` or `excluded`), `rank`, `pathways`, `concerned_goals_served`, `cautions` and `exclusions`. Each caution and exclusion is a `RuleFiring` with `rule`, `effect`, `level`, `source` and `detail`.

## Explain and what-if

```python
why = engine.explain(ctx, "suggest_gardening")
why.status    # "chosen" | "ranked" | "excluded" | "not_a_candidate"
why.firings   # the rules that fired
why.hits      # the pathway hits that proposed it
why.summary   # e.g. "suggest_gardening was proposed by ... but excluded: the user declined gardening; ..."

w = engine.what_if(ctx, {"robot_states": ["available"]})
w.diff.chosen_before, w.diff.chosen_after, w.diff.no_longer_excluded
```

## Enrichment

```python
engine.record_experience({
    "robot_id": "aria",
    "event_type": "user_requests_help",
    "strategy_id": "offer_help",
    "outcome": "accepted",              # accepted | declined | ignored
    "emotional_load": "positive",       # positive | negative | neutral
    "description": "Fetched the glasses; the user was glad.",
    "observed_at": "2026-11-01T10:00:00Z",   # optional, supplied by you
})
engine.set_robot_state({"robot_id": "aria", "states": ["low_battery"]})
```

Without an `id`, the experience id is a hash of its content, so recording the same experience twice is a no-op (`created=False`). Pass a different `observed_at` to record a real repeat.

## Judge hook (optional)

The paper validates the drawn strategy with an LLM judge. ContextCue leaves that step to the caller:

```python
from contextcue import JudgeVerdict

def judge(context, candidate):
    ok = my_checker(context, candidate)   # your code; may call anything
    return JudgeVerdict(strategy=candidate.id, approved=ok, note="...")

decision = engine.decide(ctx, judge=judge)
```

The judge sees the feasible candidates in rank order and the first one it approves is chosen. It can only veto, never add a candidate. A judge may also return a plain `bool`. Decisions are deterministic only if the judge is.

## Stores

`GraphStore` is a `Protocol`. `MemoryStore` and `Neo4jStore` implement it, and you can add your own: implement the methods in `contextcue/store/base.py` and run the store-parametrised tests against it.

`open_store()` picks a store from the environment:

| Variable | Default | |
|---|---|---|
| `CONTEXTCUE_STORE` | `neo4j` | `neo4j` or `memory` |
| `CONTEXTCUE_NEO4J_URI` | `bolt://127.0.0.1:7687` | |
| `CONTEXTCUE_NEO4J_USER`, `CONTEXTCUE_NEO4J_PASSWORD` | unset | only if your Neo4j has authentication on |
| `CONTEXTCUE_NEO4J_DATABASE` | server default | |

## Ontology

```python
from contextcue.ontology import build_ontology, schema_summary, export_owl
from contextcue.seed import seed_dataset, seed_graph

onto = build_ontology()            # Owlready2 ontology in a fresh World
owl = export_owl(seed_dataset())   # RDF/XML bytes, TBox + synthetic individuals
doc = seed_graph()                 # validated GraphDocument
```

## Command line

| Command | |
|---|---|
| `contextcue seed [--reset]` | load the seed into Neo4j |
| `contextcue demo [--store memory\|neo4j] [--json]` | the three scenarios with traces |
| `contextcue decide FILE [--canonical]` | decide for a context JSON file (`-` for stdin) |
| `contextcue explain FILE STRATEGY` | why or why not |
| `contextcue schema` | the ontology as JSON |
| `contextcue export-owl [-o FILE] [--with-seed]` | the ontology as OWL |
| `contextcue serve [--host --port]` | the HTTP server |
| `contextcue-mcp` | the MCP server (stdio) |
