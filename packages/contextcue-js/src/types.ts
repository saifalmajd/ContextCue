// Types of the ContextCue HTTP API. They mirror the server's OpenAPI schema
// (packages/contextcue/openapi.json); a test checks the enumerations against it.

export const ACTIVITIES = [
  "gardening",
  "music",
  "reading",
  "walk",
  "video_call_family",
  "medication",
  "hydration",
  "memory_game",
  "rest",
] as const;
export type Activity = (typeof ACTIVITIES)[number];

export const EVENT_CONTEXTS = ["health", "daily_living", "family", "social", "leisure", "other"] as const;
export type EventContext = (typeof EVENT_CONTEXTS)[number];

export const STRATEGY_KINDS = [
  "encouragement",
  "reminder",
  "reassurance",
  "suggestion",
  "help_offer",
  "companionship",
  "acknowledgement",
  "check_in",
] as const;
export type StrategyKind = (typeof STRATEGY_KINDS)[number];

export const PREFERENCE_STRENGTHS = ["avoid", "dislike"] as const;
export type PreferenceStrength = (typeof PREFERENCE_STRENGTHS)[number];

export const OUTCOMES = ["accepted", "declined", "ignored"] as const;
export type Outcome = (typeof OUTCOMES)[number];

export const EMOTIONAL_LOADS = ["positive", "negative", "neutral"] as const;
export type EmotionalLoad = (typeof EMOTIONAL_LOADS)[number];

export type Pathway = "emotion" | "interest" | "experience";
export type Via = "user_emotion" | "robot_emotion" | "interest" | "experience";
export type Rule = "maladaptive" | "missing_capability" | "state_limit" | "right_to_decline" | "user_preference";
export type Verdict = "feasible" | "caution" | "excluded";

// ------------------------------------------------------------------ inputs

/** A user preference: give exactly one of `activity` and `strategy_kind`. */
export type UserPreference =
  | { activity: Activity; strategy_kind?: null; strength: PreferenceStrength }
  | { activity?: null; strategy_kind: StrategyKind; strength: PreferenceStrength };

export interface EventInput {
  /** Id of an Event in the graph, e.g. `user_requests_help`. */
  type: string;
  /** Defaults to the event's default context. */
  context?: EventContext | null;
  /** The activity the event is about, e.g. the activity the user declined. */
  target_activity?: Activity | null;
}

/** Everything `decide` needs. */
export interface Context {
  robot_id: string;
  event: EventInput;
  /** The user's detected emotion: one of the 32 Plutchik emotions. */
  user_emotion?: string | null;
  /** The robot's own emotion; omit to derive it from the event. */
  robot_emotion?: string | null;
  /** Active RobotState ids; omit to use the robot's stored state. */
  robot_states?: string[] | null;
  /** Interest ids to treat as active for this decision (e.g. a preset); omit to use the stored ones. */
  active_interests?: string[] | null;
  /** Activities the user declined in this interaction (right to decline). */
  declined_activities?: Activity[];
  user_preferences?: UserPreference[];
}

/** Fields to change for a what-if question; fields left out keep their value. */
export type ContextChanges = Partial<Omit<Context, "robot_id">>;

export interface ExperienceInput {
  robot_id: string;
  event_type: string;
  strategy_id: string;
  outcome: Outcome;
  emotional_load: EmotionalLoad;
  description: string;
  context?: EventContext | null;
  /** ISO-8601 time. */
  observed_at?: string | null;
  /** Omit to derive a stable id from the content. */
  id?: string | null;
}

// ------------------------------------------------------------------ trace

export interface NodeRef {
  label: string;
  id: string;
}

export interface Edge {
  start: NodeRef;
  type: string;
  end: NodeRef;
  properties: Record<string, string>;
}

export interface PathwayHit {
  pathway: Pathway;
  via: Via;
  strategy: string;
  path: Edge[];
  evidence: Record<string, string>;
}

export interface RuleFiring {
  rule: Rule;
  effect: "exclude" | "caution";
  level: string | null;
  source: NodeRef | null;
  detail: string;
}

export interface ResolvedEmotion {
  id: string;
  intensity: string;
  kind: string;
  source: "context" | "appraisal";
  expanded_to: string[];
}

export interface Resolved {
  robot: { id: string; name: string; role: string; personality: string; capabilities: string[] };
  event: {
    id: string;
    name: string;
    actor: string;
    context: string;
    context_source: "context" | "default";
    target_activity: string | null;
    concerns: string[];
  };
  user_emotion: ResolvedEmotion | null;
  robot_emotion: ResolvedEmotion | null;
  active_states: string[];
  state_source: "context" | "graph";
  triggering_interests: string[];
  /** Whether the active interests came from the context or the graph. */
  interest_source?: "context" | "graph";
  declined_activities: string[];
  user_preferences: UserPreference[];
}

export interface FeasibilityEntry {
  strategy: string;
  verdict: Verdict;
  firings: RuleFiring[];
}

export interface RankEntry {
  strategy: string;
  rank: number;
  caution_severity: number;
  pathway_count: number;
  concerned_goals_served: number;
  past_declines: number;
  support: number;
  targets_event_activity: boolean;
  direct_emotion_links: number;
}

export interface JudgeVerdict {
  strategy: string;
  approved: boolean;
  note: string;
}

export interface Trace {
  engine_version: string;
  inputs: Context;
  resolved: Resolved;
  pathways: Record<Pathway, PathwayHit[]>;
  union: string[];
  feasibility: FeasibilityEntry[];
  ordering: { keys: string[]; ranked: RankEntry[] };
  judge: JudgeVerdict[] | null;
}

// ------------------------------------------------------------------ outputs

export interface Candidate {
  id: string;
  name: string;
  description: string;
  kind: string;
  focus: string;
  type: string;
  target_activity: string | null;
  verdict: Verdict;
  /** 1-based rank among feasible strategies; null when excluded. */
  rank: number | null;
  pathways: Pathway[];
  concerned_goals_served: string[];
  cautions: RuleFiring[];
  exclusions: RuleFiring[];
}

export interface Decision {
  schema_version: string;
  status: "selected" | "no_feasible_strategy" | "all_vetoed";
  chosen: Candidate | null;
  caution_flags: RuleFiring[];
  robot_emotion: ResolvedEmotion | null;
  alternatives: Candidate[];
  summary: string;
  trace: Trace;
}

export interface Explanation {
  strategy: string;
  status: "chosen" | "ranked" | "excluded" | "not_a_candidate";
  rank: number | null;
  hits: PathwayHit[];
  firings: RuleFiring[];
  summary: string;
  decision_status: string;
  chosen: string | null;
}

export interface WhatIf {
  baseline: Decision;
  hypothetical: Decision;
  changed_fields: string[];
  diff: {
    chosen_before: string | null;
    chosen_after: string | null;
    chosen_changed: boolean;
    newly_excluded: string[];
    no_longer_excluded: string[];
    added_candidates: string[];
    removed_candidates: string[];
  };
}

export interface ExperienceRecorded {
  id: string;
  created: boolean;
  robot_id: string;
  event_type: string;
  strategy_id: string;
  context: string;
  outcome: string;
}

export interface RobotStateResult {
  robot_id: string;
  previous: string[];
  states: string[];
}

export interface Robot {
  id: string;
  name: string;
  role: string;
  personality: string;
  capabilities: string[];
  states: string[];
}

export interface Health {
  status: string;
  version: string;
}

/** The ontology schema returned by `GET /v1/schema`. */
export interface Schema {
  iri: string;
  classes: Record<string, Record<string, { type: string; required: boolean; many: boolean; values?: string[] }>>;
  relations: Array<{ type: string; owl: string; from: string; to: string; doc: string }>;
}
