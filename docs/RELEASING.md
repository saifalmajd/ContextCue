# Releasing

Releases are made by the maintainers. **Nothing is published automatically from a branch**: publishing starts only when a maintainer pushes a version tag.

## Checklist

1. Make sure CI is green on `main`.
2. Set the version in three places:
   - `packages/contextcue/src/contextcue/_version.py`;
   - `packages/contextcue-js/package.json`;
   - `CHANGELOG.md`, by moving *Unreleased* under the new version with today's date.
3. Regenerate the schema (`python packages/contextcue/scripts/export_openapi.py`) and the evaluation (`python scripts/measure.py --http http://127.0.0.1:8000 --coverage`). Update the README numbers if they changed.
4. Build and check locally:

   ```bash
   cd packages/contextcue && python -m build && twine check dist/*
   cd ../contextcue-js && npm ci && npm test && npm pack --dry-run
   ```

5. Commit, then tag: `git tag v0.1.0 && git push origin v0.1.0`.
6. `.github/workflows/release.yml` builds the wheel and sdist and publishes them to PyPI through **trusted publishing**, so no token is stored. It then publishes the npm package with provenance. Before the first release:
   - configure the PyPI project `contextcue` with this repository and workflow as a trusted publisher;
   - add an `NPM_TOKEN` secret, or configure npm trusted publishing.
7. Create the GitHub release from the tag, with the CHANGELOG section as its notes.

## Local release artifacts

Build and check everything without publishing anything:

```bash
python3 -m venv /tmp/cc-release && . /tmp/cc-release/bin/activate
pip install build twine
cd packages/contextcue && rm -rf dist && python -m build && twine check dist/*
unzip -l dist/*.whl | grep voice/samples                 # the seven test clips must be in the wheel
cd ../contextcue-js && npm ci && npm test && npm pack     # contextcue-client-<version>.tgz
cd ../.. && docker compose build server                  # the server image
```

Then install the wheel alone in a fresh environment and run the offline demo, which needs no key, no microphone and no network:

```bash
python3 -m venv /tmp/cc-check && . /tmp/cc-check/bin/activate
pip install "packages/contextcue/dist/contextcue-<version>-py3-none-any.whl[ui]"
contextcue-robot --offline-demo --stt simulated --yes --sample pill_it --sample gardening_en --states low_battery
contextcue-ui --store memory --offline-demo        # http://127.0.0.1:7860
```

`dist/` is git-ignored. The artifacts are not uploaded anywhere by these steps.

## Deployment

ContextCue is meant to run **next to the robot, on one machine or a private network**, not as a public service.

| What | How |
|---|---|
| Engine and HTTP API | `docker compose up -d --build --wait`, then `docker compose exec server contextcue seed`. Both services bind to 127.0.0.1. Set `CONTEXTCUE_API_TOKEN` before exposing the API to anything else, and turn Neo4j authentication on (`NEO4J_AUTH`, then `CONTEXTCUE_NEO4J_USER` and `CONTEXTCUE_NEO4J_PASSWORD`) |
| Interface with voice | On the computer with the microphone and speaker, install the wheel with `[ui,voice]` (or `contextcue[ui,voice]` from PyPI once it is published), then `contextcue-ui --store neo4j` (or `--store memory`). The browser needs a secure origin for the microphone: 127.0.0.1 works, a remote address needs HTTPS in front of it |
| Robot runner | `contextcue-robot --adapter desktop ...` today; a robot-specific adapter once the robot is confirmed (see [voice.md](voice.md)). Always with an operator present |
| LLM keys | from the environment of the process that needs them (`GEMINI_API_KEY`, ...), never in files of the repository or in images |

Do not use `contextcue-ui --share` with real users: it opens a public link.

## Versioning

Versions follow semantic versioning:

- **major**: the `Decision` schema or a public API changes incompatibly (`Decision.schema_version` changes with it);
- **minor**: new features, strategies or relationships;
- **patch**: fixes.

Because decisions are byte-for-byte deterministic, a change to the seed or to the ordering can change decisions. Call it out in the CHANGELOG.
