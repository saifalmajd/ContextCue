# Voice and robot support

ContextCue's engine decides which communication strategy is feasible. The voice and robot adapters sit around it: they turn speech into the text the agent reads, speak the reply, and run the same turn on a robot. Like the server, the MCP wrapper, the agent layer and the interface, they are adapters: the core never imports them (`tests/test_package.py` checks it).

```mermaid
flowchart LR
    mic["Push to talk<br/>(browser, robot or file)"] --> checks{"no audio · silence<br/>too long?"}
    checks -- yes --> msg["Short spoken message<br/>no decision"]
    checks -- no --> stt["Speech to text<br/>Whisper (local) or simulated"]
    stt --> chat["chat_turn: the same path as typing<br/>LLM reads → OCC appraisal → engine filters → LLM picks among feasible → reply"]
    chat --> tts["Text to speech<br/>say · espeak-ng · simulated"]
    tts --> out["Browser player<br/>or robot.speak"]
    out --> stop["robot.stop()<br/>always, also on disconnect"]
```

## The call page: a hands-free conversation

`contextcue-call` serves a page for talking with the robot the way you talk to a person: start the conversation once, speak, and the robot answers out loud; talk over it and it stops to listen. The screen shows Aria's name, the call timer and one dark circle. Rings come in from outside and sink into the circle while you speak; two arcs orbit it while Aria thinks; while she talks, rings leave the circle and fade, a stronger one on each louder syllable, in the flat colour of the robot's emotion for that reply (Plutchik's eight families, each with one colour; dark for small talk). The circle greys out while muted. Below it, Aria's words appear as she says them (the server sends each sentence's text just before its audio), then the robot's mood, a *Why this?* button that opens the decision, and how long the answer took. A small pill above *Mute* and *End call* draws your microphone as moving bars, dark while you are heard. Space mutes and unmutes; a soft tone marks the start and end of a call. Everything else is under **Settings**, in five tabs: *General* (language, captions, typing, test clips), *Model* (the language model for this call), *Reply* (the last reply with what was decided and ruled out, the turn's timing, *That helped* / *Not now*), *Robot* (the robot's state and interest preset for this call only; the graph is not changed) and *About* (which recogniser, voice and LLM are in use, and the privacy note). An *Offline demo* tag marks scripted replies. The Gradio interface is mounted at `/console` as the operator's view, sharing the engine.

<p align="center"><img src="assets/call.png" alt="The call page while the robot speaks: rings in the colour of its emotion leave the circle, its words appear as it says them, then its mood, Why this?, the answer time, and the microphone pill above Mute and End call" width="760"></p>

```mermaid
sequenceDiagram
    participant U as User
    participant B as Browser (call page)
    participant S as contextcue-call
    U->>B: speaks
    Note over B: voice activity detection:<br/>speech starts, 0.76 s of quiet ends it
    B->>S: the utterance, 16 kHz PCM (WebSocket)
    S->>S: Whisper → converse(): small talk, or the engine decides → reply
    S-->>B: the reply text, then audio one sentence at a time
    B->>U: plays sentence 1 while sentence 2 is synthesised
    U->>B: talks over the robot
    B->>S: interrupt (the rest of the reply is dropped)
```

How it behaves:

- **Turn-taking in the browser.** The page measures the microphone level against the room's noise and starts an utterance after about 80 ms of speech; 0.76 s of quiet ends it. While the robot speaks, the user must be louder and speak for about 200 ms to interrupt, so the robot's own voice (after the browser's echo cancellation) does not cut it off. Headphones make this more reliable.
- **Streaming speech.** The reply is split into sentences; the first is spoken as soon as it is synthesised, and the rest follow while it plays.
- **Small talk decides nothing.** A greeting, thanks or "how are you" gets a short, warm reply that suggests nothing, and the engine is not asked (`Agent.converse` returns a `ChatTurn`). Anything about health, feelings, plans, family or a request goes through the engine as before.
- **Written for speech.** Replies are one or two short sentences in the user's language, with formal but warm "Lei" in Italian, and no ids or technical words; the explanation is shown under *Settings → Reply*, not spoken. The last six exchanges are passed along so the wording follows on, but they never change the decision (tested). What the user declined stays declined for the rest of the call, so the robot does not propose it again (tested).
- **Pauses.** If the user pauses mid-sentence and goes on before the robot answers, the page sends both parts together, so the first half is not lost.
- **Quiet failures.** Silence and short noises are ignored without a word. Every other failure is said out loud with the messages below, and never turns into a guessed decision.
- **Labels.** The page shows which recogniser, voice and LLM are in use, and marks the offline demo's scripted replies and any simulated provider.

```bash
pip install -e "packages/contextcue[ui,voice,kokoro]"
contextcue-call --download-voice                 # Kokoro's model, once (350 MB)
contextcue-call --store memory --offline-demo    # http://127.0.0.1:7870/
```

With `--offline-demo` the LLM is scripted: it knows the three demo situations (spoken in English or Italian) and answers greetings, thanks, goodbyes and "how are you" with a few fixed lines. Anything else gets a spoken "in this offline demo I only know a few situations", never a guessed reply. An open conversation needs a real LLM: see [Choosing the language model](#choosing-the-language-model). Local models on the development machine took 26–50 s a turn (`qwen2.5-coder:7b`; `qwen3.5:2b` gave no answer in 400 s), measured while other work kept the machine heavily loaded: worth measuring again on an idle machine, but well beyond a natural pause either way.

The page refuses WebSocket connections from other web pages (a different `Origin`), so an open browser tab cannot drive the robot or write experiences. When the call's model is hosted (Claude, Gemini, Groq, OpenRouter), the page says what the user says is sent, as text, to that company.

### Choosing the language model

The model only writes Aria's words: it reads the situation, picks among the options the engine already found safe, and phrases the reply. Whichever model is used, it cannot bring back an option the robot's rules excluded.

Pick it when starting the page, or per call in **Settings → Model**. The settings list every provider, grey out the ones this computer cannot use (with what to set up), and offer each provider's models as chips. The choice applies to that call only and is remembered by the browser; the "Offline demo" tag and the privacy line follow it. The page never asks for a key: keys stay in the environment.

| `--llm` | Models in Settings | Needs | What you say goes to |
|---|---|---|---|
| `demo` (same as `--offline-demo`) | scripted | nothing | nowhere |
| `claude` | `haiku`, `sonnet`, `opus` | Claude Code installed and signed in (`claude`, then `/login`) | Anthropic, under your Claude plan |
| `anthropic` | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` | the `[claude]` extra, and `ANTHROPIC_API_KEY` or `ant auth login` | Anthropic, billed to the API account |
| `gemini` | `CONTEXTCUE_GEMINI_MODEL` | `GEMINI_API_KEY` | Google |
| `groq`, `openrouter` | `CONTEXTCUE_GROQ_MODEL`, `CONTEXTCUE_OPENROUTER_MODEL` | `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Groq, OpenRouter |
| `ollama` | `CONTEXTCUE_OLLAMA_MODEL` | Ollama running, and that variable set | nowhere |
| `auto` (default) | | | the providers with a key, in the order of [setup.md](setup.md); without any, the offline demo |

`--model` names the model for `--llm`, for example `contextcue-call --llm claude --model sonnet`.

**Claude with your Claude Code login.** `--llm claude` runs the `claude` command you already use, once per step (`claude -p`), so the request goes out under your own sign-in and counts toward your Claude plan's usage limits, as when you use Claude Code yourself. ContextCue never reads Claude Code's credentials or calls the API with them: only the installed command does. Each run has no tools, no MCP servers, no settings files and no saved session, starts in an empty folder, and gets only the step's system prompt and text. `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` are removed from its environment, so a key in your shell is never billed by mistake. Three things keep a call quick. The command takes about 2 s to start, so two `claude` processes per model are started ahead of time (`CONTEXTCUE_CLAUDE_WARM`, 0–4, default 2) and each answers one request only, then ends, so nothing carries over between requests; they are replaced in the background and renewed before they are eight minutes old, a model nobody has used for ten minutes lets its processes end, and a request that finds none ready starts the command as before. Each waiting process takes about 100 MB of memory. In a call, small talk comes back with its reply in the first request, and for a decision one request both chooses among the engine's shortlist (checked against it exactly as before) and writes the reply, so a turn needs one request for small talk and two for a decision, not three. If the model does not answer, the engine's choice and the template reply are used at once, without asking it again.

Measured with Haiku only (Sonnet and Opus were not timed again) on the development machine, which other work kept loaded:

| | Before | Now |
|---|---|---|
| Model's part, small talk | about 7 s (two requests; earlier, load 40–80) | 2.3–4.1 s (load about 30) |
| Model's part, a decision | 12–14 s (three cold requests, timed alongside the new code at load about 30) | 5.5–9.4 s |
| A spoken decision on the call page, to the first word | about 26 s (earlier, load 40–80) | 8.5–15.5 s (load 30–60) |

"To the first word" counts from the end of the user's speech as the page detects it, which itself waits for 0.76 s of quiet. The spoken turn is Whisper (0.5–6.5 s here, depending on the load), the model, and Kokoro's first sentence (0.7–2.2 s). Claude's own response time varies most: the same short request took 1.5 s to 7 s of API time within a few minutes. Expect less on an idle machine.

**The Claude API.** `--llm anthropic` uses the official `anthropic` SDK with effort `low`. Opus and Sonnet get the server-side fallback for declined requests. Install it with `pip install -e "packages/contextcue[claude]"`. It was tested with a fake client only: no key was used.

## One voice turn

`contextcue.ui.session.voice_chat_turn(services, session, clip)` is the whole turn, and both the interface and the robot runner call it:

1. **Checks before anything else.** No audio (no microphone, permission refused, empty upload), silence, or a clip longer than 30 s stop the turn here. The robot says why, for example "I didn't hear anything. Please speak again, or type instead.", and nothing is decided.
2. **Transcription.** The recogniser detects whether the user spoke English or Italian. A detection outside these two falls back to the likelier of them.
3. **The typed turn.** The text goes to `chat_turn`, exactly as if it had been typed. The decision, the LLM exchanges, the trace and the feedback buttons are the same: a test checks that a voice turn and a typed turn give byte-identical decisions.
4. **Speech.** The reply is spoken in the language the user spoke, so an Italian speaker gets an Italian answer on an English page.

Every stage has a time limit (transcription 30 s, the LLM turn 120 s, speech 20 s) and checks a cancel flag. The **Stop** button sets it and silences the reply. A thread cannot be killed, so a stopped stage finishes in the background and its result is dropped.

| What happened | Status | The robot says | Decision |
|---|---|---|---|
| Nothing recorded | `no_audio` | "I didn't receive any audio. Check the microphone, or type instead." | none |
| Silence, or an empty transcript | `silence` | "I didn't hear anything. Please speak again, or type instead." | none |
| Longer than 30 s | `too_long` | asks for a shorter sentence | none |
| Simulated recogniser, unknown audio | `unrecognised` | says it only knows the test clips | none |
| Recogniser crashed | `stt_failed` | asks to repeat or type | none |
| A stage ran out of time | `timeout` | nothing (the page shows the message) | none |
| Stop pressed | `cancelled` | nothing | none |
| Every LLM provider down before reading | `llm_unavailable` | "Sorry, I can't think clearly right now. Please try again in a moment." | none |
| Providers down after reading | `ok` | the strategy's description | the engine's choice, `chosen_by: engine` |
| Speech output failed | `ok` | nothing; the reply is shown | kept |

All messages exist in English and Italian.

## Speech providers

Two small protocols, `SpeechToText.transcribe(clip, language)` and `TextToSpeech.synthesize(text, language)`, keep the providers replaceable. Everything is local and free except Gemini's voice, which is used only when asked for by name.

| Provider | Kind | Needs | Notes |
|---|---|---|---|
| `WhisperSTT` | speech to text | `pip install "contextcue[voice]"` (faster-whisper) | `base` model by default (`CONTEXTCUE_WHISPER_MODEL`). Downloaded once from Hugging Face, then offline (`HF_HUB_OFFLINE=1`). About 0.5 s per clip on an Apple M1 Max |
| `SimulatedSTT` | speech to text, **simulated** | nothing | Not recognition: it identifies the bundled test clips by their sound envelope and returns their known text. Any other audio is refused |
| `KokoroTTS` | text to speech | `pip install "contextcue[kokoro]"` and `contextcue-call --download-voice` (350 MB, once) | An open neural voice (Kokoro-82M, Apache-2.0 weights) on this computer: natural in English (`af_heart`), good in Italian (`if_sara`, or `im_nicola`); `CONTEXTCUE_KOKORO_VOICE_EN`, `CONTEXTCUE_KOKORO_VOICE_IT`. Loaded and warmed up at start. Its phonemizer and espeak-ng are GPL-3.0: they come only with this optional extra, never in the contextcue wheel |
| `GeminiTTS` | text to speech, **hosted** | `GEMINI_API_KEY` and the `[llm]` extra; `--tts gemini` | Google's voices; the reply text goes to Google. Model `CONTEXTCUE_GEMINI_TTS_MODEL` (default `gemini-2.5-flash-preview-tts`), voice `CONTEXTCUE_GEMINI_TTS_VOICE` (`Aoede`). Tested with a fake client only: no key was used |
| `SayTTS` | text to speech | macOS | Voices Samantha (en) and Alice (it); `CONTEXTCUE_TTS_VOICE_EN`, `CONTEXTCUE_TTS_VOICE_IT` |
| `EspeakTTS` | text to speech | `espeak-ng` on Linux | robotic, but local |
| `SimulatedTTS` | text to speech, **simulated** | nothing | a short chime instead of a voice; the reply is on screen |

`--stt auto` picks Whisper when the `[voice]` extra is installed and the simulated recogniser otherwise; `--tts auto` picks Kokoro when it is installed and downloaded, then `say`, then `espeak-ng`, then the chime. Gemini is never picked automatically. The interface shows which providers are in use, and says **Simulated speech** in bold when either one is simulated.

### Test clips

`contextcue/voice/samples/` holds the three demo sentences in English and Italian, made with macOS `say` (16 kHz mono WAV), and a clip of silence. They make the demo reproducible without a microphone. They are synthetic speech: real voices, accents and background noise are not covered by them.

## Robot adapters

The target robot, its SDK and access are **not confirmed yet**, so only two adapters ship. A robot adapter (`contextcue.robot.RobotAdapter`) has:

| Method | Meaning |
|---|---|
| `connect()`, `disconnect()`, `connected` | the link to the robot; a lost link raises `RobotDisconnected` |
| `capabilities()` | capability ids as in the graph (`speech`, `display`, `mobility`, ...) |
| `states()` | active RobotState ids (`low_battery`, `speaker_muted`, ...): they replace the stored state in the decision |
| `listen(timeout)` | record **one** utterance when called; never in the background |
| `speak(clip, text)` | play the reply |
| `stop()` | safe stop: end playback and recording now; must never raise |

There is **no movement call**. ContextCue decides how the robot communicates; movement stays with the robot's own controller and its operator. A test checks that no adapter offers one.

| Adapter | What it is |
|---|---|
| `SimulatedRobot` | in memory: queued clips are what the user says, nothing is played, and `disconnect_at="connect" / "listen" / "speak"` drops the link at that step |
| `DesktopRobot` | this computer: `afplay` (macOS) or `aplay`/`paplay` (Linux) for the voice; a microphone through the optional `sounddevice` package, or clips given with `--audio` |

### A supervised turn

`supervised_turn(robot, services, session)` runs **listen → decide → speak → stop**:

1. connect, and read the robot's capabilities and state into the session; if the graph gives the robot a capability the robot does not report, the report warns;
2. listen once;
3. the same voice turn as the interface;
4. the operator approves or vetoes the reply (`approve` callback; on the command line, a y/n prompt);
5. speak;
6. `stop()`, always: after success, a veto, a failure or a disconnect at any step.

```bash
contextcue-robot --offline-demo --stt simulated --sample pill_en                          # asks before each step
contextcue-robot --offline-demo --stt simulated --yes --sample gardening_it --states low_battery
contextcue-robot --offline-demo --stt simulated --yes --sample visit_en --disconnect-at speak   # exit code 2
contextcue-robot --adapter desktop --stt whisper --audio my_question.wav                  # this computer's speaker
```

Ctrl-C stops the robot safely at any point. `--json` prints one report per turn.

### Results so far

| Where | Result |
|---|---|
| **Simulated** (`SimulatedRobot`, simulated or Whisper recognition, `say`) | Full turns for all six clips; low battery excludes the walk and gardening; a disconnect at connect, listen or speak is reported and the safe stop runs; a veto keeps the robot silent; silence gives a spoken message and no decision. Covered by `tests/test_robot.py` |
| **Desktop** (`DesktopRobot`, given clips, no playback in tests) | Full turn with an Italian clip; no microphone without `sounddevice` is reported as `no_microphone` |
| **On a robot** | **Not run.** Blocked until the robot model, SDK and access are confirmed |

The call page, measured on 2026-12-20 on an Apple M1 Max that other work kept at load average 17–124 (these times are pessimistic; measure again on an idle machine):

| Check | Result |
|---|---|
| Headless Chrome with a fake microphone playing the English pill sentence | speech detected, Whisper transcribed it exactly, the reply was spoken and the page went back to listening by itself; end of speech to first audio 2.4 s |
| Same, Italian, talking over the robot | the interruption stopped the robot and the new utterance was answered. Whisper `base` misheard "non mi va" as "non viva" from the degraded fake-microphone audio, so the scripted LLM took it for small talk; the clean clip is transcribed correctly |
| Kokoro, warm, CPU | a short English sentence 0.7 s for 2 s of speech, an Italian one 2.2 s for 3.4 s; first audio about 0.6–1 s after the reply text in the WebSocket tests |
| After an interruption | the next reply can wait for the sentence still being synthesised (up to about 3.6 s): ONNX cannot be stopped mid-sentence |

### Adding a real robot

When the robot is confirmed: write one class with the methods above, using the robot's SDK for audio in, audio out, its battery and fault states, and its emergency or safe stop. Map its states to RobotState ids in the seed (or add states), check `capabilities()` against the graph's robot, and then run the supervised turn with the operator present, including a deliberate disconnect. Report the on-device results separately from the simulated ones.

## Open decisions

These are waiting for confirmation and are not guessed in the code:

- the target robot model, its SDK and how we get access;
- whether Gemini and the deterministic-plus-LLM design are accepted as they are;
- changes to the ontology (a Standard class, user-side classes);
- the target date and the form of the first release.
