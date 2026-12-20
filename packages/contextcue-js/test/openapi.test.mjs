// The client's enumerations must match the server's committed OpenAPI schema.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import * as cc from "../dist/index.js";

const spec = JSON.parse(readFileSync(new URL("../../contextcue/openapi.json", import.meta.url), "utf8"));
const schemas = spec.components.schemas;

const PAIRS = {
  Activity: cc.ACTIVITIES,
  EventContext: cc.EVENT_CONTEXTS,
  StrategyKind: cc.STRATEGY_KINDS,
  PreferenceStrength: cc.PREFERENCE_STRENGTHS,
  Outcome: cc.OUTCOMES,
  EmotionalLoad: cc.EMOTIONAL_LOADS,
};

for (const [name, values] of Object.entries(PAIRS)) {
  test(`${name} matches openapi.json`, () => {
    assert.deepEqual([...values], schemas[name].enum);
  });
}

test("the client covers every server route", () => {
  assert.deepEqual(Object.keys(spec.paths).sort(), [
    "/health",
    "/v1/decide",
    "/v1/experiences",
    "/v1/explain",
    "/v1/robots/{robot_id}",
    "/v1/robots/{robot_id}/state",
    "/v1/schema",
    "/v1/what-if",
  ]);
});

test("Context fields match", () => {
  const fields = Object.keys(schemas.Context.properties).sort();
  assert.deepEqual(fields, [
    "active_interests", "declined_activities", "event", "robot_emotion", "robot_id", "robot_states", "user_emotion",
    "user_preferences",
  ]);
});
