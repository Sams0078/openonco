# Models (`models/`)

This directory separates lightweight tracked model metadata from gitignored binary weights:

- **`models/registry/`** — Tracked JSON manifests using the layout `<engine>/<model-name>/v<semver>.manifest.json`.
- **`models/artifacts/`** — Local binary model weights and serialized artifacts (gitignored; never commit binaries here).
