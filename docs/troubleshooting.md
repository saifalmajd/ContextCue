# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| The Conversation tab says no LLM is configured | no key and no `--offline-demo` | `--offline-demo`, or set `GEMINI_API_KEY`, or `CONTEXTCUE_LLM=ollama CONTEXTCUE_OLLAMA_MODEL=...` |
| No *Speak to the robot* section | `--stt off`, or no LLM | start with an LLM or `--offline-demo` |
| The microphone shows "No microphone…" or recording does nothing | the browser has no microphone, or permission was refused | allow the microphone for 127.0.0.1 in the browser, or use the test clips, or type |
| "The simulated recogniser only knows the test clips" | `--stt simulated` (or no `[voice]` extra) and real speech | `pip install "contextcue[voice]"` and `--stt whisper` |
| "I didn't hear anything" | silence, very quiet audio, or the recording stopped too early | speak closer to the microphone; hold the recording until the end of the sentence |
| The first Whisper turn is slow, or fails offline | the model is being downloaded, or is not cached while `HF_HUB_OFFLINE=1` | run once online, or use `CONTEXTCUE_WHISPER_MODEL=tiny` |
| Italian is transcribed as English nonsense | should not happen: the language is detected | check `CONTEXTCUE_WHISPER_MODEL` is multilingual (not a `.en` model) |
| The reply is a chime, not a voice | no `say` or `espeak-ng`, so the simulated speech is used | macOS: `say` is built in; Linux: `apt install espeak-ng` |
| "That took too long, so I stopped" | an LLM call or transcription went past its limit (120 s for the LLM turn) | check the provider; a reasoning model on a laptop (e.g. `qwen3:4b` on Ollama) can be too slow, so pick a smaller or non-reasoning model |
| "Sorry, I can't think clearly right now" | every configured provider is busy or out of quota | wait, or add a fallback: `CONTEXTCUE_LLM=gemini,groq` |
| Gemini answers 429 | the free-tier quota | the client retries after 2, 5 and 10 s; add a second provider for demos |
| `contextcue-robot` exits with 2 | the robot disconnected | the report says at which step; the safe stop ran |
| `contextcue-robot --adapter desktop` reports `no_microphone` | `sounddevice` is not installed, or no device | `pip install sounddevice`, or pass `--audio file.wav` |
| `UnknownEntityError: unknown Interest` | an interest id that is not in the graph | use the ids from the profile tab or the seed |
| Neo4j tests skipped | `CONTEXTCUE_NEO4J_URI` is not set | `docker compose up -d --wait neo4j`, then set it to `bolt://127.0.0.1:7687` |
| `contextcue seed` refuses | the graph is not empty | `contextcue seed --reset` (it deletes only ContextCue nodes) |
| mypy reports `mcp` imports missing | the `[mcp]` extra is not installed | `pip install -e "packages/contextcue[mcp]"`, as CI does |
