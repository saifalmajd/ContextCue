# Demo steps

A ten-minute demo that needs no API key, no microphone and no network once installed. Every step was run on macOS (Apple M1 Max, Python 3.11). Labels that say **simulated** mean exactly that.

## 0. Install

```bash
git clone https://github.com/Syf-Almjd/ContextCue.git
cd ContextCue
python3 -m venv .venv && . .venv/bin/activate
pip install -e "packages/contextcue[ui,llm,voice,dev]"    # [voice] is optional: it adds local Whisper
```

## 1. The engine on its own (deterministic, no LLM)

```bash
contextcue demo --store memory
```

Three scenarios with full traces: a sad user asks for help (`guide_step_by_step`), the user declines gardening (`acknowledge_choice`), the battery is low (`suggest_reading`: the memory game has as much support but was declined before; `suggest_walk` once the battery is back).

## 2. The interface, typed

```bash
contextcue-ui --store memory --offline-demo --stt simulated
```

Open <http://127.0.0.1:7860>. `--offline-demo` replaces the LLM with a scripted one that knows the three demo sentences, in English and Italian.

1. **Conversation tab.** Click the example "My daughter just called, she can't come on Sunday anymore." and **Send**. Point at the result: the robot's OCC emotion (pity → sadness), the strategy (*Suggest a video call*, the engine's rank 1, with the reason it came first), what was excluded and why (the comforting gesture: the robot has no arms), and the **Full trace**.
2. Switch **Language** to *Italiano*: the page, the trace and the replies follow.

## 3. A hands-free conversation (the call page)

```bash
pip install -e "packages/contextcue[ui,voice,kokoro]"
contextcue-call --download-voice                 # once, 350 MB
contextcue-call --store memory --offline-demo    # http://127.0.0.1:7870/
```

1. Press **Start call** and allow the microphone (headphones help: the robot then never hears itself). For the audience, turn on **Settings → Show captions**.
2. Say "Hello, how are you?" The robot answers small talk and suggests nothing; *Settings → Reply* says there was nothing to decide.
3. Say one of the demo sentences, for example "Oh no, the pill this morning, I completely forgot about it." or in Italian "Ha appena chiamato mia figlia, domenica non può più venire." The robot answers in the language you spoke, and its words appear as it says them; **Why this?** (or *Settings → Reply*) shows what it decided, what it ruled out, and how long each part of the turn took.
4. While it is talking, start speaking: it stops and listens.
5. In **Settings**, set the robot's state to *Low battery* or the interests to *Nature lover* and say a sentence again: the answer changes, and *Reply* shows why. This applies to this call only.
6. Press **That helped** in *Settings → Reply* to save the turn as an experience (without what was said), then **End call**: the microphone turns off.

No microphone? Use **Settings → Test clips**, or type there. The offline demo only knows the three demo situations and a few small-talk lines (the page says so). For an open conversation, set `GEMINI_API_KEY` in your shell and start it without `--offline-demo`.

## 4. One full voice turn

Still on the Conversation tab, under **Speak to the robot**:

1. Open **Test clips** and click `[it] Ha appena chiamato mia figlia…`. The bold **Simulated speech** label says the recogniser only knows these clips.
2. The dialogue shows *(heard)* and the transcript, the robot answers in Italian, and **The robot says** plays the reply through macOS `say`.
3. Click `[silence]`: a warning says nothing was heard, and the robot says so. No decision is made.
4. With a microphone: press **Record**, say one of the three sentences, press **Stop**. For any other sentence, restart with real recognition (next step).

![A voice turn in the interface](assets/voice-turn.png)

### With real local speech recognition

```bash
contextcue-ui --store memory --offline-demo --stt whisper    # needs the [voice] extra; Whisper runs on this computer
                                                            # its first use downloads the model (about 140 MB): do it once before the demo
```

With `--offline-demo` the scripted LLM still only understands the three sentences, but it tolerates the small differences of real recognition. With a configured LLM (below), anything can be said.

## 5. The decision boundary

1. **Robot profile tab.** Tick `low_battery` under the states and **Apply**. Back in the Conversation tab, click the clip `[en] No thanks, I don't feel like gardening today.`: the walk and gardening are excluded in the summary (battery, and the right to decline), whatever the LLM would prefer.
2. **Manual situation tab.** Choose the event *robot failed commitment*, set the agent to *robot* and tick *The robot does what it said it would do…* under *violated*. **Run**: the OCC appraisal gives shame, which maps to remorse, and the robot chooses *Apologize and repair*. Setting *Well-being* to *hinders* as well makes the OCC emotion remorse itself.

## 6. An interest preset changes the robot's response

1. **Manual situation tab:** event *user expresses boredom*, user emotion *sadness*, no other change. **Run**: *Suggest a video call*.
2. **Robot profile tab:** Preset **Nature lover** (gardening and short walks only; edit the ticks if you like), then **Apply**. The interests table now shows only those two.
3. Run the same manual situation again: *Suggest gardening*. The trace shows the interest pathway from `interest_gardening`, and `interest_source: context`.
4. With `low_battery` ticked as well, the walk stays excluded: a preset never overrides safety.

## 7. A supervised robot turn (simulator)

```bash
contextcue-robot --offline-demo --stt simulated --sample pill_en                 # answer the y/n prompts
contextcue-robot --offline-demo --stt simulated --yes --sample visit_en --disconnect-at speak
```

The second run loses the connection while speaking: the report says `disconnected`, the safe stop still runs, and the command exits with 2. Every line says **SIMULATED**.

## With a real LLM

```bash
GEMINI_API_KEY=... contextcue-ui --store memory                         # free tier; the key stays in your shell
CONTEXTCUE_LLM=gemini,ollama CONTEXTCUE_OLLAMA_MODEL=qwen3:4b GEMINI_API_KEY=... contextcue-ui --store memory
```

With the second line, a busy or rate-limited Gemini hands over to a local Ollama. On our laptop, `qwen3:4b` was too slow for a voice turn (over 60 s per call, because it reasons before answering), so pick a smaller or non-reasoning local model for a live demo, or rely on Gemini.
