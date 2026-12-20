# Privacy

ContextCue is meant for an assistive robot in someone's home, so it keeps as little as it can, and only when asked.

## What is never done

- **No background recording.** Audio is recorded only between pressing *Record* and *Stop* in the page, or while a robot adapter's `listen()` runs for one utterance.
- **No paid or cloud speech service.** Recognition (Whisper) and speech (`say`, `espeak-ng`) run on the computer. The simulated providers do not process speech at all.
- **No user data in the repository.** The seed is synthetic. The test clips are synthetic speech of three made-up sentences.

## Where data goes in one voice turn

| Data | Where | How long |
|---|---|---|
| The recording | sent by the browser to the local Gradio server, which stores it in its cache folder | **deleted as soon as it is read**, before transcription |
| The audio in memory | the server process | the length of the turn |
| The transcript | the page's dialogue (browser memory) and the session object in the server | until the page is closed or *New dialogue* is pressed; never written to disk |
| The reply audio | Gradio's cache folder, to stream it to the browser | deleted by Gradio's cache cleanup within six minutes (`delete_cache=(60, 300)`); all of it when the server stops |
| The text sent to an LLM | the configured provider (Gemini, Groq, OpenRouter) or a local Ollama | under that provider's terms. With `--offline-demo` or Ollama, nothing leaves the computer |
| An Experience saved with *Save as experience* | the graph (in memory, or Neo4j) | until the graph is reset |

**Saved experiences do not contain what was said aloud.** After a voice turn, the Experience keeps the event, the strategy, the outcome and the emotional load, and its description is the event's name. Only if the user ticks *Store what was said in saved experiences* does it keep the transcript. Typed turns keep the typed text, as before.

The reply audio could be deleted earlier only by giving up streaming it to the browser; five minutes is the trade-off. `GRADIO_TEMP_DIR` moves the cache to a folder of your choice, for example an encrypted volume.

## Cloud LLMs

When Gemini (or another hosted provider) is configured, the user's words, the robot's observations and the catalogue go to that provider for the three steps of a turn. For a real deployment with older adults this needs informed consent and an ethics review. Ollama, or the offline demo, keeps everything on the computer.
