# Design decisions

This page records the choices behind ContextCue's model and selection rules, and why each was made. It complements [architecture.md](architecture.md), which describes how the system is built.

ContextCue builds on the framework of Miccoli et al., *An Ontology-Grounded Knowledge Graph Framework for Personalized and Explainable Emotional Support in Conversational Systems* (AIxIA 2026). The paper models a user and their coping strategies. ContextCue puts the robot at the centre instead: an assistive robot supporting an older adult picks a communication strategy from its goals, interests, past experiences, artificial emotion and operational state, and it respects the user's preferences, safety and right to decline.

## Goals

- **Deterministic.** The same context on the same graph snapshot returns the same decision, byte for byte.
- **Explainable by construction.** Every choice, exclusion and caution traces back to graph nodes and relationships.
- **A reasoning layer only.** No natural-language understanding or generation, and no LLM, in the core.
- **Storage behind an interface.** Callers never talk to the database directly.

## Decisions

1. **Two roles for Emotion.** The robot has an artificial affective state, but strategy selection also needs the user's detected emotion. Both are modelled on the same Emotion nodes:
   - the user's detected emotion is an input, reached through `MANAGES`;
   - the robot's own emotion is derived by OCC-style appraisal of the event (`ELICITS`) or passed explicitly, and it `MOTIVATES` strategies.

   Both feed the emotion pathway, and the trace says which one each hit came from.
2. **The emotion set.** The 32 emotions of Plutchik's model: 8 basic emotions, 16 intensity variants and 8 dyads, with opposites and compositions. Dyads carry no intensity in Plutchik's wheel, so they are recorded as medium.
3. **One hop through emotion structure.** An intensity variant also reaches its basic emotion, and a dyad reaches its components, so grief also finds the strategies for sadness. The hop is recorded in the path.
4. **Activities are a value domain, not a class.** "Interests mapped to activities" and "the user declines an activity" need a notion of activity. It is carried as an admissible value (`CommunicationStrategy.target_activity` and the event's `target_activity`), which keeps the ontology to eight classes.
5. **User preferences travel with the request.** The ontology is centred on the robot and has no User class. Preferences arrive in the context as `{activity | strategy_kind, strength: avoid | dislike}`, and interests inherited from the user live on the robot's Interest nodes (`origin = inherited_from_user`).
6. **Scope of the right to decline.** Activities declined in the current event, or listed in `declined_activities` by the caller for the current interaction, are hard-excluded. A past `declined` experience is not a lifelong ban, but the experience pathway only returns strategies whose past outcome was `accepted`.
7. **Reduction levels.** `complete` excludes a strategy. `partial` and `significant` keep it with a caution flag, and `significant` is the more severe of the two in ordering.
8. **"Similar context" for experiences** means the same context category.
9. **Active interests** are the robot's interests with `active = true`, unless the context gives `active_interests` (for example from a profile preset), in which case exactly those of the robot's interests are used, as with `robot_states`. The trace records the source. The interest pathway does not depend on the event, as in the reference framework.
10. **Robot state from the context or the graph.** When the context gives `robot_states`, exactly those are used, which also makes what-if questions possible. Otherwise the robot's stored `IN_STATE` edges are used. The trace records which source applied.
11. **A stable ordering instead of a random draw.** The reference framework draws uniformly at random among the filtered candidates. ContextCue must be deterministic, so it orders them by:
    1. caution severity, ascending;
    2. acting on the event's own activity, first;
    3. support, descending: distinct supporting pathways minus the times the user declined the strategy in the same context;
    4. direct links to the user's and the robot's emotions, descending;
    5. number of the event's goals the strategy serves, descending;
    6. strategy id, ascending.

    A random draw avoids suggesting the same strategy every time. Here variety comes from experience instead: each decline recorded with `record_experience` cancels one pathway of support, so a strategy the user keeps refusing drops down the ranking (suggestion by the case study's supervisor, December 2026).
11b. **The knowledge-based system chooses, the LLM speaks.** The engine's rank 1 is the robot's strategy. The optional LLM layer reads the user's words and writes the reply and the explanation, but never chooses, so every decision can be explained from the graph and the trace.
12. **The judge is optional and veto-only.** The reference framework validates the drawn strategy with an LLM judge. ContextCue exposes that step as a caller-side hook that sees the ranked candidates in order. It can approve or veto them, never add one, so safety stays in the symbolic layer.
13. **No Situation node.** The request context is the active situation. `record_experience` archives a finished interaction as an Experience node, which is the reference framework's Situation → Experience transition. The id is caller-supplied or a hash of the content, so recording the same experience twice is a no-op.
14. **Maladaptive strategies stay in the graph** so the trace can explain why they are never chosen, for example insisting on a declined activity.
15. **Goals in selection.** Goals enter through appraisal (an event `CONCERNS` goals) and through the fifth ordering key (the strategy `SERVES` them).
16. **No secrets in the local stack.** The compose stack runs Neo4j with authentication off, bound to 127.0.0.1. Deployments that turn authentication on pass credentials through the environment.
17. **Voice is one more way in, not a second path.** Speech is transcribed, then sent through the same `chat_turn` as typed text, so the decision, the trace and the feedback cannot differ between voice and text (a test compares them byte for byte).
18. **Local, free and replaceable speech.** Two small protocols hide the providers. Whisper runs on the computer; speech uses the operating system's voice. A simulated recogniser and voice make the demo reproducible without a microphone, and the interface labels them as simulated.
19. **A speech failure never becomes a guess.** No audio, silence, a timeout, a cancel or an LLM outage before the situation is read stop the turn with a short spoken message and no decision. After reading, an LLM outage falls back to the engine's choice, which is always feasible.
20. **Keep what was said only when asked.** Recordings are deleted as soon as they are read, and saved experiences leave out the transcript of a voice turn unless the user opts in.
21. **A robot adapter has no movement call.** It reports capabilities and state, records one utterance on request, plays audio and stops safely. Every supervised turn ends with the safe stop, also after a disconnect, and an operator can veto the reply before the robot says it. The target robot is not confirmed, so only a simulator and a desktop adapter ship.
22. **Small talk decides nothing.** In a conversation, the LLM may say that the user is only greeting, thanking or chatting. The robot then answers briefly and suggests nothing, and the engine is not asked, so no strategy is chosen and nothing it excluded can come back. The alternative, a "user chats" event in the seed, would change the ontology, which is still being agreed. `respond()` keeps its contract and never returns small talk.
23. **A call page for talking, a console for operating.** The hands-free page (voice activity detection in the browser, sentence-by-sentence speech, interruptions) is separate from the Gradio interface, which stays as the console with every trace. Both use the same session functions and engine. Kokoro is the default voice because it is natural, local and free; Gemini's voice is optional, as it sends the reply text to Google. Replies are written for the ear (short, warm, formal "Lei" in Italian), and the explanation is shown, not spoken.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| The two store implementations drift apart | A parity test compares canonical decision JSON from both stores, and CI runs it against a real Neo4j |
| Owlready2's default world is global state | Each build uses a fresh `World()` |
| Neo4j does not guarantee result order | Every query is sorted, and the engine sorts again |
| The MCP SDK API changes between major versions | A thin wrapper that supports both 1.x and 2.x, with a test that lists the tools |
| Scope creep from the full OCC model (22 emotion types) | OCC appraisal stays a declarative `ELICITS` / `CONCERNS` mapping over the Plutchik set |
| An LLM steers the decision | The LLM is never asked to choose: the robot always uses the engine's rank 1; tests check that no prompt asks for a choice and that a turn only reads and speaks |
| The free-text reply mentions an excluded activity | Not checked by code: the reply prompt forbids it and gets only the trace's facts. The chosen strategy is always feasible, but the wording is the LLM's |
| Speech recognition mishears | The transcript is shown in the dialogue, the user can retype, and nothing is decided from silence or an empty transcript |
| A local LLM is too slow for a spoken turn | Every stage has a time limit and the robot says so; Gemini, or a smaller local model, for live demos |
| The robot hears itself and interrupts its own reply | Echo cancellation in the browser, a higher and longer threshold to interrupt while it speaks, and headphones for demos |
| The call is slow on a busy or small computer | Speech is streamed sentence by sentence, models are loaded and warmed up at start, and the page shows when it is thinking; a fast hosted LLM for open conversation |
| The demo audio is synthetic | Real voices, accents and noise are untested; the simulated recogniser is labelled as such |
