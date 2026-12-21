# Model Registry Specification

> **Status:** `In Development` (`M0` schema in [models/manifest.schema.json](../../models/manifest.schema.json)); `Planned` (`M1` loader & DB mirror)

---

## Separation of Manifests and Binary Weights

- **Tracked Metadata (`models/registry/`):** Lightweight JSON manifests committed to Git at:
  ```text
  models/registry/<engine>/<model-name>/v<semver>.manifest.json
  ```
- **Gitignored Weights (`models/artifacts/`):** Local binary weights (`.pt`, `.pth`, `.joblib`, `.onnx`) and preprocessors are strictly gitignored.
- **Schema Validation:** Every manifest must validate against [models/manifest.schema.json](../../models/manifest.schema.json) (`JSON Schema Draft 2020-12`).

---

## Lifecycle Transitions

```text
experimental  --->  candidate  --->  active  --->  deprecated
```

| Status | Meaning | Requirements |
| --- | --- | --- |
| `experimental` | Early offline prototype | Valid schema, real offline metrics, `artifact_sha256`, explicit limitations |
| `candidate` | Reviewed for local serving | `license_verified: true`, subject-grouped evaluation report linked, leakage checks passed |
| `active` | Default served model for an engine | Passed contract + security tests; at most one `active` version per `model_key` |
| `deprecated` | Superseded or withdrawn | Retained in Git history for reproducibility; not selected as default |

---

## SHA-256 Verification Rules

1. Every manifest includes `artifact_sha256` (and `preprocessor_sha256` when `preprocessor_path` is set).
2. `apps/api/app/registry/` computes the SHA-256 hex digest of the local file before deserialization.
3. On any mismatch or missing file, the registry **fails closed**: the weight file is not loaded, an error is logged, and inference endpoints return HTTP `503 Service Unavailable`.

---

## PostgreSQL `model_registry` Mirroring Plan (`M1+`)

In `M1`, `apps/api/app/db/` will mirror loaded manifest metadata (model ID, engine, version, status, `artifact_sha256`, `created_at`) into a `model_registry` database table (portable across PostgreSQL `18.6` and dev SQLite) so `/api/v1/runs` records can maintain foreign-key provenance to the exact model version that produced each run. The Git-tracked JSON files remain the source of truth.
