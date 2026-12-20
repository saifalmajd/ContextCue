# Privacy

ContextCue is meant for an assistive robot in someone's home, so it keeps as little as it can, and only when asked.

## What is never done

- **No background recording.** In the Gradio page, audio is recorded only between *Record* and *Stop*. On the call page, the microphone is open only while a conversation is on (from *Start call* to *End call*, and never while muted, with the browser's microphone indicator lit). A robot adapter's `listen()` records one utterance.
- **No paid or cloud speech service by default.** Recognition (Whisper) and speech (Kokoro, `say`, `espeak-ng`) run on the computer. The simulated providers do not process speech at all. Gemini's voice is used only when started with `--tts gemini`; then the robot's reply text (not the user's voice) goes to Google.
- **No user data in the repository.** The seed is synthetic. The test clips are synthetic speech of three made-up sentences.

## Where data goes in one voice turn

| Data | Where | How long |
|---|---|---|
| The recording | sent by the browser to the local Gradio server, which stores it in its cache folder | **deleted as soon as it is read**, before transcription |
| The audio in memory | the server process | the length of the turn |
| The transcript | the page's dialogue (browser memory) and the session object in the server | until the page is closed or *New dialogue* is pressed; never written to disk |
| The reply audio | Gradio's cache folder, to stream it to the browser | deleted by Gradio's cache cleanup within six minutes (`delete_cache=(60, 300)`); all of it when the server stops |
| The text sent to an LLM | the provider chosen at start or in the call's settings (Anthropic through Claude Code or the Claude API, Google, Groq, OpenRouter) or a local Ollama | under that provider's terms; with Claude Code, under your Claude plan's. With `--offline-demo` or Ollama, nothing leaves the computer |
| An Experience saved with *Save as experience* | the graph (in memory, or Neo4j) | until the graph is reset |

**Saved experiences do not contain what was said aloud.** After a voice turn, the Experience keeps the event, the strategy, the outcome and the emotional load, and its description is the event's name. Only if the user ticks *Store what was said in saved experiences* does it keep the transcript. Typed turns keep the typed text, as before.

The reply audio could be deleted earlier only by giving up streaming it to the browser; five minutes is the trade-off. `GRADIO_TEMP_DIR` moves the cache to a folder of your choice, for example an encrypted volume.

## In a call (the call page)

| Data | Where | How long |
|---|---|---|
| The microphone stream | the browser only | while the conversation is on. The page decides in the browser when someone is speaking; silence and background noise never leave it |
| An utterance | sent over the WebSocket to the local server, as 16 kHz PCM in memory | the length of the turn. **Never written to disk**: there is no upload file and no cache |
| What was said and replied | the page (browser memory) and the call's server object, which keeps the last six exchanges so the reply follows on | until the conversation ends or the page is closed |
| The reply audio | generated in memory, sent to the browser and played | not stored on either side |
| *That helped* / *Not now* | an Experience in the graph, **without** what was said | until the graph is reset |

The page says this under the controls, in English and Italian. A false start (a cough, a door) is dropped in the browser if it is shorter than about a quarter of a second, and quietly ignored by the server if it is silent.

## Cloud LLMs

When Gemini (or another hosted provider) is configured, the user's words, the robot's observations and the catalogue go to that provider for the three steps of a turn. For a real deployment with older adults this needs informed consent and an ethics review. Ollama, or the offline demo, keeps everything on the computer.
