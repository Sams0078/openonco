# Model Registry (`models/registry/`)

Store tracked, lightweight JSON model manifests here using the convention:

```text
models/registry/<engine>/<model-name>/v<semver>.manifest.json
```

Binary model weights and serialized artifacts must be stored locally under `models/artifacts/` (which is gitignored).
