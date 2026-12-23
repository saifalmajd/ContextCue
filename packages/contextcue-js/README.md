# contextcue-client

TypeScript client for the [ContextCue](https://github.com/Syf-Almjd/ContextCue) HTTP API.

ContextCue is a deterministic decision engine for social robots. You give it a structured context (what happened, the user's detected emotion, the robot's state) and it returns the communication strategy the robot should use, with a full explanation trace. It does not write the robot's reply.

The package has no runtime dependencies. It needs Node 18 or later, or any runtime with `fetch`.

```bash
npm install contextcue-client
```

## Usage

Start the server first (`docker compose up -d` in the ContextCue repository, then `docker compose exec server contextcue seed`).

```ts
import { ContextCueClient, ContextCueError } from "contextcue-client";

const cc = new ContextCueClient({ baseUrl: "http://127.0.0.1:8000" });

const decision = await cc.decide({
  robot_id: "aria",
  event: { type: "user_declines_activity", target_activity: "gardening" },
  user_emotion: "annoyance",
});
console.log(decision.chosen?.id); // "acknowledge_choice"
console.log(decision.summary);

// Why was gardening not suggested again?
const why = await cc.explain(
  { robot_id: "aria", event: { type: "user_declines_activity", target_activity: "gardening" } },
  "suggest_gardening",
);
console.log(why.status, why.firings[0]?.rule); // "excluded" "right_to_decline"

// What would the robot do with a full battery?
const w = await cc.whatIf(
  { robot_id: "aria", event: { type: "user_expresses_boredom" }, user_emotion: "boredom", robot_states: ["low_battery"] },
  { robot_states: ["available"] },
);
console.log(w.diff.chosen_before, "->", w.diff.chosen_after); // suggest_reading -> suggest_walk

// Enrichment
await cc.recordExperience({
  robot_id: "aria",
  event_type: "user_requests_help",
  strategy_id: "guide_step_by_step",
  outcome: "accepted",
  emotional_load: "positive",
  description: "Guided the user through a video call setup.",
});
await cc.updateRobotState("aria", ["low_battery"]);

try {
  await cc.decide({ robot_id: "aria", event: { type: "user_requests_help" }, user_emotion: "melancholy" });
} catch (err) {
  if (err instanceof ContextCueError) console.log(err.status, err.label, err.id); // 404 "Emotion" "melancholy"
}
```

| Method | Route |
|---|---|
| `health()` | `GET /health` |
| `decide(context)` | `POST /v1/decide` |
| `explain(context, strategyId)` | `POST /v1/explain` |
| `whatIf(context, changes)` | `POST /v1/what-if` |
| `recordExperience(experience)` | `POST /v1/experiences` |
| `updateRobotState(robotId, states)` | `PUT /v1/robots/{robot_id}/state` |
| `getRobot(robotId)` | `GET /v1/robots/{robot_id}` |
| `schema()` | `GET /v1/schema` |

Options: `baseUrl` (required), `token` (sent as `Authorization: Bearer`, when the server sets `CONTEXTCUE_API_TOKEN`), `timeoutMs` (default 10 000) and `fetch` (a custom implementation).

Errors are `ContextCueError` with `status` (0 for transport failures and timeouts), `label` and `id` (for 404s naming an unknown entity) and `body`.

The admissible values are exported as constants (`ACTIVITIES`, `EVENT_CONTEXTS`, `STRATEGY_KINDS`, `PREFERENCE_STRENGTHS`, `OUTCOMES`, `EMOTIONAL_LOADS`). A test checks them against the server's OpenAPI schema.

## License

MIT
