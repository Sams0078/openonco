# ADR-004: Offline Training and Checksum-Verified Artifact Registry

- **Status:** Accepted (`Planned` implementation in `M1–M3`; schema in `M0`)
- **Date:** 2026-12-21

## Context
Training ML models inside the web API process couples runtime availability to heavy GPU workloads, encourages ad-hoc untracked weights, and weakens reproducibility. Furthermore, loading unverified binary weights (`.pt`, `.pth`, `.joblib`) poses integrity and deserialization risks.

## Decision
Strictly separate offline research (`research/`) from online serving (`apps/api/`):
- All data prep, splitting, training, and evaluation happen offline in `research/`.
- `apps/api` must **never** import from `research/`.
- Every deployable model is described by a Git-tracked JSON manifest under `models/registry/<engine>/<model-name>/v<semver>.manifest.json` validated against [models/manifest.schema.json](../../models/manifest.schema.json).
- Binary weights remain gitignored in `models/artifacts/` and are verified via SHA-256 before loading (fail-closed on mismatch or missing file).

## Consequences
- **Positive:** Reproducible provenance (dataset hash, config hash, git commit SHA), clean Git history without multi-gigabyte binaries, and fail-closed artifact integrity.
- **Negative / Trade-offs:** Contributors must generate or obtain local artifacts and matching manifests before running inference endpoints.
