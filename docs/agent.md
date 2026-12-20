# Agent layer: OCC appraisal and LLM

The engine is deterministic and has no language layer: it needs a structured context and does not write the robot's reply. At the meeting on 14 December we were asked for three more things: an LLM that decides the behaviour using the OCC rules, explanations as the main focus, and an emotional appraisal that is more than a fixed table. The agent layer (`contextcue.agent`) adds them on top of the engine without changing it.

```text
user text ──► extract (LLM) ──► OCC appraisal (rules) ──► engine.decide (graph)
                                                               │
          reply + explanation (LLM) ◄── choice among the feasible candidates (LLM)
```

The engine stays the safety layer. It alone decides which strategies are feasible, and the LLM only chooses among them. Like the server and the MCP wrapper, the agent depends on the core and the core never imports it (`tests/test_package.py`).

## The four steps

1. **Extraction (LLM).** The model reads what the user said and what the robot observed. It returns the event type, the target activity, the user's emotion (one of the 32), the activities the user declined, and the OCC appraisal variables. Every id is checked against the catalogues. A wrong answer gets one retry with the error in the prompt, and a second failure raises `LLMOutputError`.
2. **OCC appraisal (rules, no LLM).** `appraise(frame, goals, standards)` turns the appraisal variables into OCC emotions, picks the dominant one, and maps it to a Plutchik emotion. That emotion is passed to the engine as `robot_emotion`, so it replaces the fixed `ELICITS` edge. The same frame always gives the same emotions.
3. **Choice (LLM).** The model sees the engine's best feasible candidates: their kind, description, pathways, goals served and cautions. It also sees the appraisal and the user's emotion, and chooses one. If it names a strategy that is not in the list, answers badly twice, or every provider is down, the engine's rank 1 is used.
4. **Narration (LLM).** The model writes the robot's reply and an explanation in the first person. It may use only the facts listed by `explanation_facts`, which come from the appraisal and the engine's trace: the event, the robot's emotion and why, the pathways, the goals served, the cautions, and the strategies excluded and why. Without an LLM, after a bad answer, or when every provider is down, the reply is the strategy's description and the explanation is the list of facts.

`Agent.feedback(turn, outcome, emotional_load)` records the finished turn as an Experience through `record_experience`. This is the paper's Situation to Experience step, so the next decision can use what happened.

## The OCC rules

The appraisal follows the structure of Ortony, Clore and Collins (1988), from the robot's point of view.

| Branch | Variable | Emotions |
|---|---|---|
| Consequences of events for the robot's goals | `goal_effects`: goal, promotes or hinders, degree | current: joy, distress. Prospect: hope, fear |
| Consequences for the user | `user_fortune`, `user_fortune_degree` | happy-for, pity |
| Actions of agents, against the robot's standards | `agent`, `standards`: standard, upholds or violates, degree | robot: pride, shame. User: admiration, reproach |
| Compounds | both of the above | gratification, remorse, gratitude, anger |

**Intensity.** Each emotion gets a score:

- **Goals:** degree (slight 1, moderate 2, strong 3) × the goal's priority (low 0.6, medium 0.8, high 1.0).
- **Prospects:** the goal score is also multiplied by the likelihood (low 0.5, medium 0.75, high 1.0).
- **The user's fortune and the standards:** the degree alone.
- **Compounds:** the higher score of their two parts.

A score below 2 is low, from 2 to 3 medium, and from 3 high. The dominant emotion is the one with the highest score. Ties go to compounds first, then attribution, prospects, well-being and the user's fortunes (`TIE_ORDER`).

**Mapping to Plutchik.** Each OCC emotion maps to one Plutchik emotion per intensity (`OCC_TO_PLUTCHIK`):

| OCC | low | medium | high |
|---|---|---|---|
| joy, gratification | serenity | joy | ecstasy |
| distress | pensiveness | sadness | grief |
| hope | interest | optimism | optimism |
| fear | apprehension | fear | terror |
| happy-for, pride | serenity | joy | joy |
| pity | pensiveness | sadness | sadness |
| shame | pensiveness | remorse | remorse |
| admiration | acceptance | trust | admiration |
| reproach | disapproval | disapproval | disapproval |
| remorse | remorse | remorse | remorse |
| gratitude | acceptance | love | love |
| anger | annoyance | anger | anger |

Some choices are deliberate:

- pity and anger stop at medium, because grief or rage towards an older adult is not a sensible state for an assistive robot;
- reproach stays at disapproval;
- the default standards treat the user's choices, including saying no, as legitimate (`respect_user_autonomy`).

**Standards.** OCC judges actions against standards, and the ontology has no class for them yet. The agent keeps five default standards in its configuration:

- respect the user's autonomy;
- the user cares for their health;
- asking for help is sensible;
- the robot keeps its commitments;
- the robot never pressures the user.

## Choosing among the candidates

The LLM gets the engine's first `shortlist_size` feasible candidates (3 by default). It also gets every candidate that ties with the last of them on the engine's ranking keys. The engine breaks those ties by strategy id, which says nothing about the situation, so telling them apart is the LLM's job. For example, when the user misses a medication, ten candidates tie on all three keys, and `remind_medication` would be fourth only because of the alphabet.

## Running it

```bash
pip install -e "packages/contextcue[llm,dev]"

contextcue-agent --store memory demo            # three scenarios, a scripted LLM plays the model
GEMINI_API_KEY=... contextcue-agent --store memory demo --live
GEMINI_API_KEY=... contextcue-agent --store memory --language Italian say "Oggi non ho voglia di uscire"
contextcue-agent --store memory demo --json     # the full turn: extraction, appraisal, decision, LLM exchanges
```

### Which LLM

The default is Gemini (`gemini-3.5-flash-lite`, free tier); set `CONTEXTCUE_GEMINI_MODEL` to change the model. One turn makes three calls (reading, choice, reply), plus one when an answer has to be redone.

Busy or rate-limited answers (HTTP 429, 500, 503, 504) are retried after 2, 5 and 10 seconds. If more than one provider is configured, the next one takes over instead, so a Gemini outage during a demo does not stop the robot. `OpenAICompatibleClient` covers every provider with an OpenAI-style API:

| Provider | Key | Model variable (default) |
|---|---|---|
| Gemini | `GEMINI_API_KEY` | `CONTEXTCUE_GEMINI_MODEL` (`gemini-3.5-flash-lite`) |
| Groq (free tier, no card) | `GROQ_API_KEY` | `CONTEXTCUE_GROQ_MODEL` (`openai/gpt-oss-120b`) |
| OpenRouter (free models) | `OPENROUTER_API_KEY` | `CONTEXTCUE_OPENROUTER_MODEL` (`openai/gpt-oss-20b:free`) |
| Ollama (local, no limits) | none | `CONTEXTCUE_OLLAMA_MODEL` (`qwen3:8b`; Qwen3 runs without its reasoning phase, which makes it faster) |

Without `CONTEXTCUE_LLM`, every provider with a key is used in the order of the table (Ollama only when its model variable is set). `CONTEXTCUE_LLM=groq,gemini` sets the order explicitly. The trace records which provider answered each call. Any other provider only needs the `LLMClient` protocol, a single `generate(task, system, prompt, json_mode)` method.

From Python:

```python
from contextcue import Engine, MemoryStore
from contextcue.agent import Agent, GeminiClient

agent = Agent(Engine(MemoryStore.from_seed()), GeminiClient())
turn = agent.respond("My daughter just called, she can't come on Sunday anymore.")
turn.appraisal.dominant      # OCCEmotion(type='pity', intensity='high', plutchik='sadness', ...)
turn.selection.strategy      # 'suggest_video_call_family'
turn.reply, turn.explanation
agent.feedback(turn, "accepted", "positive")

# In a conversation: small talk gets a ChatTurn (a reply, no decision); the rest an AgentTurn.
history = [("Hello!", "Hello! It's lovely to hear from you.")]
turn = agent.converse("Thanks, that's kind of you.", history=history)   # ChatTurn: turn.strategy is None

# Without an LLM, from a structured situation (e.g. set in the interface):
Agent(Engine(MemoryStore.from_seed())).decide(
    {"type": "user_missed_medication"},
    {"goal_effects": [{"goal": "goal_well_being", "effect": "hinders", "degree": "strong"}],
     "prospect": "future", "likelihood": "medium"},
)
```

## Open points

These are things to agree on, between us and with Maria Grazia, plus one that is done:

- **Standards in the ontology.** They are configuration for now. A `Standard` class, with an `UPHOLDS` or `VIOLATES` edge from events, would put them in the graph and in the trace.
- **Seed content for the appraisal (done).** Every Plutchik emotion the OCC rules can produce now motivates at least one strategy (a test checks it). For example, remorse motivates `apologize_and_repair` and disapproval motivates the gentle reminders. The seed also has an event for the robot's own mistakes, `robot_failed_commitment`, which elicits remorse. A real Gemini run showed the gap: the user blamed the robot for a missed reminder, and the graph had neither a matching event nor an apology strategy.
- **Goals from the store.** `GraphStore` has no call that lists a robot's goals with their priority, so `AgentConfig.from_seed()` reads them from the seed. A `get_goals(robot_id)` method would let the agent read them from Neo4j.
- **Which LLM.** Gemini as in the paper, with Groq or a local Ollama as fallback. Only the client changes.
- **Determinism.** The engine is deterministic and the appraisal rules are too, but the LLM steps are not. Every exchange is kept in `AgentTurn.exchanges`, and each step falls back to the engine when the answer is not valid.
