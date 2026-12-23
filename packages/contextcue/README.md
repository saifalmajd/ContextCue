# contextcue

**A deterministic, explainable decision engine that lets a social robot choose how to respond, from the situation, the user's emotion and the robot's own state.**

You give ContextCue a structured context: what happened, the user's detected emotion, and the robot's state. It picks a communication strategy from an ontology-grounded knowledge graph (Owlready2 and Neo4j) and returns:

- the chosen strategy;
- caution flags;
- every alternative it considered, with its reasons;
- a JSON trace of the nodes, relationships and query results that produced the choice.

It does not process language and does not write the robot's reply. The core has no LLM, no randomness and no hidden state, so the same context on the same graph always gives byte-identical decisions.

```bash
pip install contextcue              # library + CLI
pip install "contextcue[server]"    # + FastAPI server
pip install "contextcue[mcp]"       # + MCP server
```

```python
from contextcue import decide

d = decide({
    "robot_id": "aria",
    "event": {"type": "user_declines_activity", "target_activity": "gardening"},
    "user_emotion": "annoyance",
})
print(d.chosen.id)    # acknowledge_choice: the robot respects the refusal
print(d.summary)
```

```bash
contextcue demo --store memory        # the three built-in scenarios, with traces
```

Selection follows Miccoli et al. (AIxIA 2026), adapted to the robot's side. There are three parallel graph queries:

- **emotion:** strategies for the user's emotion, and those the robot's own OCC-appraised emotion motivates;
- **interest:** the robot's active interests trigger aligned activities;
- **experience:** strategies accepted in past experiences of the same context.

The union of their results is filtered:

- **hard-exclude** what the robot's state, its capabilities or the user's preferences rule out, and anything that pushes an activity the user declined;
- **caution-flag** partial conflicts.

The survivors are then ordered by a stable, documented key, in place of the paper's random draw; a strategy the user declined ranks lower the next time.

Documentation, the Docker stack and the TypeScript client are at <https://github.com/Syf-Almjd/ContextCue>.

MIT licensed. By Saifalmajd M H Almassri and Tommaso Valenzano.
