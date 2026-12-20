# Ontology

The ContextCue ontology adapts the reference paper's user-centred model to a **robot-centred** one. The robot is the anchor. Its goals, interests, experiences, operational state and artificial emotions decide how it communicates with the older adult it supports.

The ontology is built with Owlready2 (`contextcue.ontology`). To print it as data, run `contextcue schema`; to write it as OWL, run `contextcue export-owl`. The IRI is `urn:contextcue:ontology#`.

```mermaid
flowchart LR
    R["Robot"]
    I["Interest"]
    G["Goal"]
    X["Experience"]
    S["RobotState"]
    EV["Event"]
    EM["Emotion"]
    CS["CommunicationStrategy"]

    R -->|HAS_INTEREST| I
    R -->|PURSUES| G
    R -->|HAS_EXPERIENCE| X
    R -->|IN_STATE| S
    X -->|OF_EVENT| EV
    X -->|USED_STRATEGY| CS
    EV -->|"ELICITS (OCC appraisal)"| EM
    EV -->|CONCERNS| G
    EM -->|MOTIVATES| CS
    CS -->|MANAGES| EM
    I -->|TRIGGERS| CS
    CS -->|SERVES| G
    S -->|"LIMITS {partial | significant | complete}"| CS
    EM -->|"INTENSITY_OF · COMPOSED_OF · HAS_OPPOSITE"| EM
```

## Classes and attributes

R = required, O = optional. Every enumerated attribute is an OWL data property whose range is a `DataOneOf` listing its admissible values. Validation reads the values from that range.

| Class | Meaning | Attributes and admissible values |
|---|---|---|
| **Robot** | Identity, characteristics and capabilities of the robot | `name` R; `role` R ∈ {assistive_companion, health_monitor, social_mediator}; `personality` R ∈ {warm, calm, playful, formal}; `capabilities` R ⊆ {speech, mobility, display, audio_playback, video_call, gesture, reminder_scheduling} |
| **Interest** | The robot's own interests and those inherited from the user | `name` R; `context` R ∈ {sporting, relational_social, family, work, academic, leisure, art_culture, technology, other} (paper, Table 1); `origin` R ∈ {robot, inherited_from_user}; `active` R (boolean) |
| **Goal** | Assistive objectives pursued by the robot | `name` R; `priority` R ∈ {low, medium, high}; `description` O |
| **Experience** | Past events and interactions with their outcomes | `description` R; `context` R ∈ EventContext; `outcome` R ∈ {accepted, declined, ignored}; `emotional_load` R ∈ {positive, negative, neutral}; `observed_at` O (ISO-8601) |
| **RobotState** | Current operational state and available resources | `name` R; `category` R ∈ {energy, mobility, availability, communication} |
| **Event** | Observed occurrence, including the user's behaviour towards the robot | `name` R; `actor` R ∈ {user, robot, environment}; `default_context` R ∈ EventContext |
| **Emotion** | Affective state: the robot's artificial emotion and the user's detected emotion | `intensity` R ∈ {low, medium, high}; `kind` R ∈ {basic, intensity_variant, dyad} |
| **CommunicationStrategy** | Communicative action supporting a user behaviour or assistive goal | `name` R; `description` R; `kind` R ∈ {encouragement, reminder, reassurance, suggestion, help_offer, companionship, acknowledgement, check_in}; `focus` R ∈ {problem, emotion}; `type` R ∈ {adaptive, maladaptive}; `target_activity` O ∈ Activity; `required_capabilities` R ⊆ capabilities |

- EventContext = {health, daily_living, family, social, leisure, other}.
- Activity = {gardening, music, reading, walk, video_call_family, medication, hydration, memory_game, rest}.

Every individual also has an `id`, its IRI name in lowercase snake_case, unique across all classes.

## Relationships

| Relationship | From → To | Meaning | Paper analogue |
|---|---|---|---|
| `HAS_INTEREST` | Robot → Interest | interests the robot holds | hasInterestIn |
| `PURSUES` | Robot → Goal | assistive objectives | (new) |
| `HAS_EXPERIENCE` | Robot → Experience | longitudinal memory | hasExperience |
| `IN_STATE` | Robot → RobotState | current state; written by `set_robot_state` | Person has Symptom |
| `OF_EVENT` | Experience → Event | what happened | Situation archived as Experience |
| `USED_STRATEGY` | Experience → CommunicationStrategy | what the robot did | |
| `ELICITS` (functional) | Event → Emotion | the robot's emotion when it observes the event (OCC appraisal) | Situation causes Emotion |
| `CONCERNS` | Event → Goal | goals the event bears on (OCC desirability) | |
| `MOTIVATES` | Emotion → CommunicationStrategy | the robot's emotion motivates a strategy | Emotion triggers Strategy |
| `MANAGES` | CommunicationStrategy → Emotion | the strategy addresses the user's emotion | Strategy manages Emotion |
| `TRIGGERS` | Interest → CommunicationStrategy | interest-aligned activity | Interest triggers Strategy |
| `SERVES` | CommunicationStrategy → Goal | goal alignment, used in ordering | |
| `LIMITS {level}` | RobotState → CommunicationStrategy | the state reduces the resources the strategy needs; in OWL, sub-properties `limitsPartially`, `limitsSignificantly` and `limitsCompletely` of `limits` | reducesResourcesFor |
| `INTENSITY_OF` | Emotion → Emotion | Plutchik intensity variant of a basic emotion | descends |
| `COMPOSED_OF` | Emotion → Emotion | Plutchik dyad made of two basic emotions | composes |
| `HAS_OPPOSITE` | Emotion → Emotion | Plutchik opposite | hasOpposite |

OWL properties carry no attributes, which is why the `LIMITS` level is encoded as three sub-properties. In Neo4j they become one relationship type with a `level` property.

## Emotions

The 32 emotions follow Plutchik's model:

- **8 basic** (intensity medium): joy, trust, fear, surprise, sadness, disgust, anger, anticipation.
- **16 intensity variants**, one low and one high for each basic emotion: serenity/ecstasy, acceptance/admiration, apprehension/terror, distraction/amazement, pensiveness/grief, boredom/loathing, annoyance/rage, interest/vigilance.
- **8 dyads**: love, submission, awe, disapproval, remorse, contempt, aggressiveness, optimism. Plutchik gives dyads no intensity, so they are recorded as medium.
- **Opposites**: joy–sadness, trust–disgust, fear–anger, surprise–anticipation.

The same Emotion nodes serve two roles. The user's detected emotion is an input, reached through `MANAGES`. The robot's own emotion is derived by appraisal through `ELICITS`, or passed explicitly, and reached through `MOTIVATES`.

## The synthetic seed

The seed has 94 nodes and 228 relationships, all invented: no real person and no real data. Aria is an `assistive_companion` with a `warm` personality. It has every capability except `gesture`, so the comforting-gesture strategy is infeasible, which shows up as a why-not explanation.

- **Goals**: well_being (high), autonomy (high), social_engagement (medium).
- **Interests**: gardening, music, reading, family, walking (all inherited from the user), memory games (the robot's own), and choir (inherited, **inactive**).

### Events and their appraisal

| Event | Actor | Default context | ELICITS (robot emotion) | CONCERNS |
|---|---|---|---|---|
| `user_requests_help` | user | daily_living | apprehension | well_being, autonomy |
| `user_expresses_sadness` | user | other | pensiveness | well_being |
| `user_expresses_loneliness` | user | social | pensiveness | social_engagement, well_being |
| `user_declines_activity` | user | leisure | acceptance | autonomy |
| `user_accepts_activity` | user | leisure | joy | autonomy, well_being |
| `user_expresses_boredom` | user | leisure | interest | well_being, social_engagement |
| `user_missed_medication` | user | health | apprehension | well_being |
| `user_inactive_for_long` | user | daily_living | apprehension | well_being |
| `family_visit_cancelled` | environment | family | pensiveness | social_engagement |

### Communication strategies

| Strategy | Kind | Focus | Type | Activity | Requires |
|---|---|---|---|---|---|
| `offer_help` | help_offer | problem | adaptive | - | speech, mobility |
| `guide_step_by_step` | help_offer | problem | adaptive | - | speech, display |
| `reassure` | reassurance | emotion | adaptive | - | speech |
| `keep_company` | companionship | emotion | adaptive | - | speech, mobility |
| `encourage_small_step` | encouragement | problem | adaptive | - | speech |
| `praise_effort` | encouragement | emotion | adaptive | - | speech |
| `acknowledge_choice` | acknowledgement | emotion | adaptive | - | speech |
| `offer_alternative_activity` | suggestion | problem | adaptive | - | speech, display |
| `suggest_gardening` | suggestion | problem | adaptive | gardening | speech, mobility |
| `suggest_music` | suggestion | emotion | adaptive | music | speech, audio_playback |
| `suggest_reading` | suggestion | problem | adaptive | reading | speech, display |
| `suggest_walk` | suggestion | problem | adaptive | walk | speech, mobility |
| `suggest_video_call_family` | suggestion | emotion | adaptive | video_call_family | speech, video_call |
| `suggest_memory_game` | suggestion | problem | adaptive | memory_game | speech, display |
| `remind_medication` | reminder | problem | adaptive | medication | speech, reminder_scheduling |
| `remind_hydration` | reminder | problem | adaptive | hydration | speech |
| `check_in` | check_in | emotion | adaptive | - | speech |
| `suggest_rest` | suggestion | emotion | adaptive | rest | speech |
| `offer_comforting_gesture` | companionship | emotion | adaptive | - | gesture |
| `insist_on_activity` | suggestion | problem | **maladaptive** | - | speech |
| `change_subject` | companionship | emotion | **maladaptive** | - | speech |

As in the paper, the maladaptive strategies stay in the graph only so that the trace can explain why they are never chosen. For example, experience `exp_012` records that insisting after a refusal once "worked". The experience pathway finds that experience, and the maladaptive rule removes the strategy.

### Robot states and their limits

| State | complete (exclude) | significant (caution) | partial (caution) |
|---|---|---|---|
| `available` | - | - | - |
| `low_battery` | suggest_walk, suggest_gardening | keep_company, suggest_video_call_family, offer_help | suggest_music |
| `critical_battery` | suggest_walk, suggest_gardening, keep_company, offer_help, suggest_video_call_family, suggest_music, suggest_memory_game, suggest_reading, guide_step_by_step, offer_alternative_activity | - | - |
| `charging` | suggest_walk, suggest_gardening, keep_company | offer_help | - |
| `limited_mobility` | suggest_walk | suggest_gardening, offer_help | keep_company |
| `display_unavailable` | suggest_reading, suggest_memory_game | offer_alternative_activity, guide_step_by_step | - |

### Experiences

There are 13 past experiences across the daily_living, leisure, health, family and social contexts. Their outcomes are mixed: accepted, declined and ignored. Only accepted ones feed the experience pathway. The full list is in [`seed.py`](../packages/contextcue/src/contextcue/seed.py).
