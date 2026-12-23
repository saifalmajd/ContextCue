// Runs against a live server when CONTEXTCUE_URL is set (CI starts one).
import assert from "node:assert/strict";
import { test } from "node:test";

import { ContextCueClient, ContextCueError } from "../dist/index.js";

const url = process.env.CONTEXTCUE_URL;
const opts = { skip: url ? false : "CONTEXTCUE_URL is not set" };

test("live: the three demo scenarios", opts, async () => {
  const c = new ContextCueClient({ baseUrl: url });
  assert.equal((await c.health()).status, "ok");
  const sad = await c.decide({ robot_id: "aria", event: { type: "user_requests_help" }, user_emotion: "sadness" });
  assert.equal(sad.chosen?.id, "guide_step_by_step");
  const declined = await c.decide({
    robot_id: "aria",
    event: { type: "user_declines_activity", target_activity: "gardening" },
    user_emotion: "annoyance",
  });
  assert.equal(declined.chosen?.id, "acknowledge_choice");
  const low = { robot_id: "aria", event: { type: "user_expresses_boredom" }, user_emotion: "boredom", robot_states: ["low_battery"] };
  const w = await c.whatIf(low, { robot_states: ["available"] });
  assert.equal(w.diff.chosen_before, "suggest_reading");
  assert.equal(w.diff.chosen_after, "suggest_walk");
  await assert.rejects(c.getRobot("nobody"), (e) => e instanceof ContextCueError && e.status === 404);
});
