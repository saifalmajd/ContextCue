# Contributing to ContextCue

Thank you for helping. This guide covers how to set up, what we check, and the rules the engine must keep.

## Ground rules

- **The core stays deterministic.** Nothing under `packages/contextcue/src/contextcue/` outside `server/` and `mcp/` may read the clock, use randomness, make network calls (other than the store's own connection) or call an LLM. `tests/test_package.py` enforces this.
- **The core never imports the adapters.** `server/` and `mcp/` depend on the core, never the reverse.
- **Explainability is part of the output.** A new rule or pathway must show up in the trace, with the nodes and relationships that produced it.
- **Seed data stays synthetic.** Never add real people's data, not even anonymised.
- **Sources first.** Changes to the ontology or the selection rules should cite the paper or another reference, and record the decision and its reason in `docs/design.md`.

## Setup

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e "packages/contextcue[server,mcp,ui,dev]"
docker compose up -d neo4j                 # for the Neo4j tests
```

## Checks

In `packages/contextcue`:

```bash
ruff check src tests scripts
ruff format --check src tests scripts
mypy
CONTEXTCUE_NEO4J_URI=bolt://127.0.0.1:7687 pytest --cov=contextcue
```

In `packages/contextcue-js`:

```bash
npm ci && npm test
```

If you changed the HTTP API, regenerate the schema and update the TypeScript types:

```bash
python packages/contextcue/scripts/export_openapi.py
```

## Changing the ontology or the seed

1. Add admissible values to `vocabulary.py`, attributes to `ontology.CLASSES`, and relationships to `ontology.RELATIONS`.
2. Update `seed.py`. The seed is validated through Owlready2 when it is built, so a wrong value fails loudly.
3. Keep `docs/ontology.md` in step, and run the tests against both stores.

## Adding a store

Implement the `GraphStore` protocol in `store/base.py`. Every list must be sorted, and reads inside `snapshot()` must see one consistent state. Then add your store to the `store` fixture in `tests/conftest.py`, so the pathway, determinism and parity tests run against it.

## Commits and pull requests

- Keep each commit to one logical change, with a message that says what changed and why.
- Fill in the pull request template and add a CHANGELOG entry under *Unreleased*.
- CI must pass.

By contributing, you agree that your contributions are licensed under the MIT License and that you follow the [Code of Conduct](CODE_OF_CONDUCT.md).
