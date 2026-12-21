# Reproducibility Standards

> **Status:** `Implemented` (dependency lockfiles) / `Planned` (`M2–M3` experiment tracking)

Every offline training run and benchmark reported in OpenOnco must be reproducible from locked dependencies, versioned configs, fixed seeds, and verified dataset hashes.

---

## 1. Environment Locking
- **Python (`apps/api`):** Locked via [apps/api/uv.lock](../apps/api/uv.lock) (`Python 3.12.10`, `torch 2.11.0+cu128`, `scikit-learn`). Restore with:
  ```bash
  cd apps/api
  uv sync --extra research --extra dev --frozen
  ```
- **Frontend (`apps/web`):** Locked via [apps/web/package-lock.json](../apps/web/package-lock.json) (`Next.js 16.5.3`). Restore with `npm ci`.

## 2. Deterministic Seeds
- Every experiment config in `configs/experiments/` must declare an explicit integer `seed`.
- Training scripts in `research/training/` must seed Python `random`, `numpy`, and `torch` (and record deterministic CuDNN flags when running on CUDA).

## 3. Dataset & Config Hashing
- Record `dataset_sha256` (hash of the dataset split manifest) and `config_sha256` (hash of the YAML/JSON config file under `configs/experiments/`) in the generated model manifest.
- Record the exact `git_commit_sha` of the code used to run the experiment (working tree must be clean before generating `candidate` or `active` manifests).

## 4. Artifact Checksum Verification
- After training writes weights to `models/artifacts/`, compute its SHA-256 digest and store it in `models/registry/<engine>/<model-name>/v<semver>.manifest.json`.
- Validate the manifest against [models/manifest.schema.json](../models/manifest.schema.json) before marking a run complete.

## 5. Re-Run Checklist
Before adding a row to [docs/models/BENCHMARKS.md](models/BENCHMARKS.md):
- [ ] `git status` was clean during the training/evaluation run.
- [ ] `dataset_sha256`, `config_sha256`, `seed`, and `git_commit_sha` are recorded in the manifest.
- [ ] Offline report saved under `research/evaluation/reports/` (summary linked in `BENCHMARKS.md`).
- [ ] Leakage checks (`apps/api/tests/leakage/` / `research/validation/`) passed.
