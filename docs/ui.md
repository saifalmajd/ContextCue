# Interface (Gradio)

At the meeting on 14 December we were asked for an interface where everything can be configured and tried. `contextcue.ui` is that interface: a Gradio page on top of the agent layer ([agent.md](agent.md)) and the engine. It is an adapter like the server and the MCP wrapper, so the core never imports it.

```bash
pip install -e "packages/contextcue[ui,dev]"

contextcue-ui --store memory                      # no LLM: the Manual situation tab works, the Conversation tab is off
GEMINI_API_KEY=... contextcue-ui --store memory   # everything
contextcue-ui --store memory --offline-demo       # scripted LLM that knows the three demo sentences, no key needed
contextcue-ui --store memory --llm claude --model sonnet   # Claude through your Claude Code login
contextcue-ui --store neo4j                       # on the Neo4j graph (CONTEXTCUE_NEO4J_* variables)
```

The page opens on http://127.0.0.1:7860. `--port` and `--host` change the address, and `--share` gives a temporary public link. The **Language** menu at the top switches the whole page between English and Italian, results included, without losing what is on the page. The values stay the same ids underneath, so nothing sent to the agent depends on the language. The robot's replies follow the same switch, and the profile can set a different reply language.

## The four tabs

Every tab with a result has the inputs on the left and the result on the right: a short summary (robot emotion, strategy, who chose it, what was excluded), the explanation for the user, and the feedback buttons once there is something to react to. The full trace sits under both columns, because its tables need the width.

| Tab | What it does |
|---|---|
| Conversation | The user's words go through the whole agent: the LLM reads the situation, the OCC rules give the robot's emotion, the engine filters and ranks, the robot uses its first strategy, and the LLM writes the reply. The trace shows each step, and the raw LLM exchanges are in a separate panel. Optional fields: what the robot observes and the activities the user declined. |
| Manual situation | You set the event, the user's emotion and every OCC variable by hand. No LLM is needed, but it can be switched on for the choice and the reply. The result is shown next to the decision with the graph's fixed emotion (`ELICITS`), so you can see what the appraisal changes. |
| Robot profile | Goal priorities, the robot's standards (editable table), active states, reply language, LLM on or off, and the model (a Gemini model name, or a choice such as `demo` or `claude:sonnet`). Changes apply to your session only. The states can also be saved in the graph with `set_robot_state`. The robot's capabilities and interests are shown read-only. |
| Experiences | Under each result you can save the turn as an Experience (accepted, declined or ignored, with its emotional load). This tab lists the experiences recorded in the session. The next decisions use them through the experience pathway. |

## How it is built

- **`ui/session.py`** holds all the behaviour and does not import Gradio. Each button calls one function there (`chat_turn`, `voice_chat_turn`, `manual_turn`, `apply_profile`, `apply_interests`, `save_states`, `record_feedback`), and `trace_markdown` and `comparison_markdown` format the results. The tests in `tests/test_ui.py` call these functions directly.
- **`ui/app.py`** only builds the page and wires the events. Each visitor has their own `Session`, kept in a `gr.State`. The engine and the LLM client are shared.
- **`ui/i18n.py`** has the English and Italian strings, and **`ui/names.py`** the readable names of the graph ids (events, strategies, emotions, goals, states, standards) and of the appraisal values. Both languages must have the same keys, and a test checks it. Ids the page does not know, such as a standard added in the profile, fall back to their own name.

## Voice

The Conversation tab has a **Speak to the robot** section when an LLM (or `--offline-demo`) is on:

- **Push to talk:** press *Record*, speak, press *Stop*, or upload a WAV. The handler transcribes the audio and calls the same `chat_turn` as the *Send* button, so the summary, the trace and the feedback work in the same way for voice and text. Typing always stays available.
- **The robot says:** the reply, spoken in the language the user spoke, and played automatically.
- **Test clips:** the three demo sentences in English and Italian, and silence, for a demo without a microphone.
- **Stop** cancels the turn at the next stage and silences the reply.
- The providers in use are named on the page, and **Simulated speech** is shown in bold when the recogniser or the voice is simulated.

```bash
contextcue-ui --store memory --offline-demo --stt simulated   # reproducible, no microphone needed
contextcue-ui --store memory --stt whisper                    # real local recognition ([voice] extra), any LLM
```

The behaviour is `voice_chat_turn` in `ui/session.py`; failures, providers and the robot runner are described in [voice.md](voice.md), and what is kept in [privacy.md](privacy.md).

## Interest presets

The **Robot profile** tab has an *Interests* section: a preset (*As in the graph*, *Nature lover*, *Sociable*, *Calm, indoors*) fills the ticks of the robot's interests, which can then be edited. *Apply* sets them for the session only. They reach the engine as `active_interests`, so only those interests feed the interest pathway, and the trace says `interest_source: context`. With the nature preset, a sad user who says they are bored gets *Suggest gardening* instead of *Suggest a video call*. Presets never touch the feasibility rules: with a low battery, the walk stays excluded.

## Known limits

- Goals, events and activities come from the seed (`AgentConfig.from_seed()`), because the store has no call to list them. With `--store neo4j` the graph must contain the same ids.
- Profile changes are not saved anywhere: a new session starts from the seed values. Only the states (on request) and the experiences are written to the graph.
- Without an LLM, the robot's reply is the strategy's description and the explanation is the list of facts from the trace.
