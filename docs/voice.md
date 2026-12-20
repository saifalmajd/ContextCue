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

Two small protocols, `SpeechToText.transcribe(clip, language)` and `TextToSpeech.synthesize(text, language)`, keep the providers replaceable. Everything shipped is local and free: no key and no paid service.

| Provider | Kind | Needs | Notes |
|---|---|---|---|
| `WhisperSTT` | speech to text | `pip install "contextcue[voice]"` (faster-whisper) | `base` model by default (`CONTEXTCUE_WHISPER_MODEL`). Downloaded once from Hugging Face, then offline (`HF_HUB_OFFLINE=1`). About 0.5 s per clip on an Apple M1 Max |
| `SimulatedSTT` | speech to text, **simulated** | nothing | Not recognition: it identifies the bundled test clips by their sound envelope and returns their known text. Any other audio is refused |
| `SayTTS` | text to speech | macOS | Voices Samantha (en) and Alice (it); `CONTEXTCUE_TTS_VOICE_EN`, `CONTEXTCUE_TTS_VOICE_IT` |
| `EspeakTTS` | text to speech | `espeak-ng` on Linux | robotic, but local |
| `SimulatedTTS` | text to speech, **simulated** | nothing | a short chime instead of a voice; the reply is on screen |

`--stt auto` picks Whisper when the `[voice]` extra is installed and the simulated recogniser otherwise; `--tts auto` picks `say`, then `espeak-ng`, then the chime. The interface shows which providers are in use, and says **Simulated speech** in bold when either one is simulated.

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

### Adding a real robot

When the robot is confirmed: write one class with the methods above, using the robot's SDK for audio in, audio out, its battery and fault states, and its emergency or safe stop. Map its states to RobotState ids in the seed (or add states), check `capabilities()` against the graph's robot, and then run the supervised turn with the operator present, including a deliberate disconnect. Report the on-device results separately from the simulated ones.

## Open decisions

These are waiting for confirmation and are not guessed in the code:

- the target robot model, its SDK and how we get access;
- whether Gemini and the deterministic-plus-LLM design are accepted as they are;
- changes to the ontology (a Standard class, user-side classes);
- the target date and the form of the first release.
