# HTTP API

`contextcue serve` (or the `server` service in `docker-compose.yml`) starts a FastAPI app on `127.0.0.1:8000`. The interactive docs are at `/docs`, and the machine-readable schema is at `/openapi.json`. A copy of that schema is committed at [`packages/contextcue/openapi.json`](../packages/contextcue/openapi.json), and a test keeps it current.

| Method and path | Body | Answer |
|---|---|---|
| `GET /health` | | `{"status": "ok", "version"}`; does not touch the graph |
| `POST /v1/decide` | `Context` | `Decision` |
| `POST /v1/explain` | `{"context": Context, "strategy_id"}` | `Explanation` |
| `POST /v1/what-if` | `{"context": Context, "changes": ContextChanges}` | `WhatIf` |
| `POST /v1/experiences` | `ExperienceInput` | `ExperienceRecorded`: **201** when created, **200** when it already existed |
| `PUT /v1/robots/{robot_id}/state` | `{"states": [...]}` | `RobotStateResult` |
| `GET /v1/robots/{robot_id}` | | the robot's identity, capabilities and states |
| `GET /v1/schema` | | the ontology with admissible values |

The models are those of the [Python API](api-python.md). `/v1/decide` returns the same JSON as `Decision.to_json()` in the library.

## Status codes

| Code | When | Body |
|---|---|---|
| 404 | an id is not in the graph | `{"detail": "unknown Emotion: 'melancholy'", "label": "Emotion", "id": "melancholy"}` |
| 422 | the body does not fit the schema (e.g. `"declined_activities": ["skydiving"]`) | FastAPI validation errors |
| 401 | a token is configured and the request lacks it | `{"detail": "missing or wrong bearer token"}` |

## Authentication

By default the API is open and meant for 127.0.0.1. Set `CONTEXTCUE_API_TOKEN` to make every `/v1` route require `Authorization: Bearer <token>`; `/health` stays open. Choose your own token. The project ships none.

## Example

```bash
curl -s -X POST http://127.0.0.1:8000/v1/decide \
  -H 'content-type: application/json' \
  -d '{"robot_id": "aria",
       "event": {"type": "user_declines_activity", "target_activity": "gardening"},
       "user_emotion": "annoyance"}' | jq '{status, chosen: .chosen.id, summary}'
```

```json
{
  "status": "selected",
  "chosen": "acknowledge_choice",
  "summary": "Chose acknowledge_choice (rank 1 of 7 feasible, 2 excluded): proposed by the emotion and experience pathways; serves the event's goals: goal_autonomy; no cautions."
}
```

Excluded candidates carry their reasons:

```bash
... | jq '.alternatives[] | select(.verdict == "excluded") | {id, rule: .exclusions[0].rule, detail: .exclusions[0].detail}'
```

```json
{"id": "insist_on_activity", "rule": "maladaptive", "detail": "maladaptive strategies are kept for why-not explanations and never chosen"}
{"id": "suggest_gardening", "rule": "right_to_decline", "detail": "the user declined gardening; the robot does not push it again"}
```

A context can set the robot's active interests for one decision (for example from a profile preset); left out, the interests stored in the graph are used:

```bash
curl -s -X POST http://127.0.0.1:8000/v1/decide -H 'content-type: application/json' \
  -d '{"robot_id": "aria", "event": {"type": "user_expresses_boredom"}, "user_emotion": "sadness",
       "active_interests": ["interest_gardening", "interest_walking"]}' \
  | jq '{chosen: .chosen.id, source: .trace.resolved.interest_source, interests: .trace.resolved.triggering_interests}'
```

```json
{"chosen": "suggest_gardening", "source": "context", "interests": ["interest_gardening", "interest_walking"]}
```

Without `active_interests` the same request chooses `suggest_video_call_family`. An unknown interest id answers 404 with `"label": "Interest"`.

To call the API from TypeScript, use [`contextcue-client`](../packages/contextcue-js/README.md).
