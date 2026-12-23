# OpenOnco

OpenOnco is an open-source, local-first research platform for blood-cancer screening research across complete blood count (CBC) hematology data and peripheral blood-smear imaging.

> **Research-Only & No-PHI Disclaimer**
>
> OpenOnco is **research software only**. It is **not** a medical device, is **not** cleared or approved for clinical diagnosis, triage, or treatment decisions, and must **never** be used as a substitute for qualified hematology or oncology evaluation.
>
> **Do not upload, commit, or share real patient data, Protected Health Information (PHI), or Personally Identifiable Information (PII)** in this repository, issues, pull requests, screenshots, or local test fixtures.

---

## What's Implemented (`v0.1.0`)

Release tag [`v0.1.0`](https://github.com/Sams0078/openonco/releases/tag/v0.1.0) delivers the end-to-end deterministic research vertical slice (`M0–M4`) live on `main`:

- **Local-First Stack:** FastAPI modular monolith (`apps/api`, Python `3.12.10` via `uv`), Next.js `16.5.3` frontend (`apps/web`, App Router + Turbopack), and PostgreSQL `18.6` persistence (`SQLAlchemy 2.x` + `Alembic` migrations, `postgresql+psycopg://`).
- **`/cbc` — Hematology CBC Baseline (`rule_baseline_v0`):** Unit-explicit normalization (`g/dL` ↔ `g/L`, `10^9/L` ↔ `/µL`, `10^12/L` ↔ `million/µL`, `fL`), draft adult research reference-range flagging (`low` / `normal` / `high`), derived ratios (`NLR`, `PLR`, `WBC/Platelet`) with zero-denominator guards, and PostgreSQL persistence (`POST /api/v1/cbc/analyze`).
- **`/imaging` — Privacy-First Blood-Smear IQA (`iqa_baseline_v0`) + Optional Single-Cell ONNX Inference (`M5.2`):** Magic-byte & extension validation (`JPEG`, `PNG`, `WebP`, `BMP`), upload size limits (`413`) and disguised-file rejection (`415`), unconditional in-memory EXIF/metadata stripping, deterministic IQA metrics (Laplacian blur score, brightness, contrast, clipping, `pass`/`warning`/`reject`), optional SHA-256 verified local CPU ONNX Runtime single-cell classification (`vision-bloodmnist-resnet18 v0.1.0`, 8 calibrated cell-class probabilities at `T=0.96592`, automatic IQA-reject abstention, and graceful `model_unavailable` fallback when local `.onnx` weights are absent), and **zero raw image bytes stored** in PostgreSQL (`POST /api/v1/imaging/analyze`).
- **`/history` — Analysis Run History Dashboard:** Paginated run list ordered newest-first with engine filters (`All`, `Hematology (CBC)`, `Vision (Imaging)`), joined structured detail view (`cbc_records` / `imaging_records` including calibrated BloodMNIST prediction summaries when run), and cascading delete (`GET /api/v1/runs`, `GET /api/v1/runs/{run_id}`, `DELETE /api/v1/runs/{run_id}`).
- **`research/bloodmnist/` — Offline BloodMNIST Training, Calibration & ONNX Export (`M5`):** Isolated `research/` PyTorch workspace (`resnet18`, `64×64`, class-weighted loss, validation macro-F1 selection, validation-fitted temperature scaling `T=0.9659`, single-shot test evaluation `98.57%` accuracy / `0.9863` macro-F1 / `0.0045` calibrated ECE) exporting a single-file ONNX artifact + SHA-256 verified registry manifest (`models/registry/vision/vision-bloodmnist-resnet18/v0.1.0.manifest.json`).
- **Verification & CI:** **83 passing `apps/api` `pytest` tests** (including live PostgreSQL persistence, SHA-256 fail-closed ONNX inference, & Alembic migration round-trip) + **7 passing offline `research` tests**, plus `ruff`, `mypy` (strict), `bandit`, `pip-audit`, `tsc --noEmit`, `eslint`, `next build`, and GitHub Actions (`api-ci`, `web-ci`).

---

## Screenshots

Captured locally on `v0.1.0` using synthetic demo values (`SYNTHETIC_DEMO_001` — no real patient data):

### CBC Analysis — Unit-Explicit Input Form (`/cbc`)

![OpenOnco CBC Hematology Analysis Input Form](docs/screenshots/cbc-analysis-input.png)

### CBC Analysis — Baseline Run Summary, Derived Indices & Disclaimers (`/cbc`)

![OpenOnco CBC Baseline Run Summary and Derived Indices](docs/screenshots/cbc-analysis-results.jpg)

---

## Current Status Matrix

OpenOnco tracks progress using a five-label status taxonomy:

- **`Implemented`** — Present and verified in the repository today.
- **`In Development`** — Actively being authored in the current milestone.
- **`Planned`** — Scoped for an upcoming milestone (`v0.1.0`+ or `v1.0.0`).
- **`Experimental`** — Research prototype work requiring offline validation before serving.
- **`Future Research`** — Scoped to `V2.0–V5.0` RFCs; no source code or empty folders on disk.

| Area | Target Milestone | Status | Notes |
| --- | --- | --- | --- |
| Repository skeleton, hygiene files, proposed `AGPL-3.0` license, `uv` & Next.js `16.5.3` env | `v0.1.0` (Bootstrap) | `Implemented` (`Completed`) | Commit `59c97d4` |
| Foundation documentation, manifest schema, ADRs, RFCs, templates | `v0.1.0` (`M0`) | `Implemented` (`Completed`) | Commits `be08937`–`6c0b49e` |
| FastAPI modular monolith core, PostgreSQL `18.6` schema & Alembic, manifest registry, Next.js shell & CI | `v0.1.0` (`M1`) | `Implemented` (`Completed`) | `/health`, `/models`, fail-closed SHA-256 registry, `api-ci` & `web-ci` |
| Hematology CBC deterministic baseline engine (`rule_baseline_v0`), persistence & `/cbc` UI | `v0.1.0` (`M2`) | `Implemented` (`Completed`) | Unit conversion, derived ratios, zero-denominator guards (`POST /api/v1/cbc/analyze`) |
| Vision EXIF-safe upload pipeline, IQA baseline (`iqa_baseline_v0`), persistence & `/imaging` UI | `v0.1.0` (`M3`) | `Implemented` (`Completed`) | Magic-byte checks, in-memory EXIF strip, zero raw bytes stored (`POST /api/v1/imaging/analyze`) |
| Analysis run history API & interactive `/history` dashboard | `v0.1.0` (`M4`) | `Implemented` (`Completed`) | Paginated `GET/DELETE /api/v1/runs`, joined details, cascading delete (Docker packaging deferred) |
| Offline BloodMNIST PyTorch training, calibration & SHA-256 manifest export | `M5` | `Implemented` (`Completed`) | `resnet18` (`64×64`): test acc `0.9857`, macro-F1 `0.9863`, `T=0.9659`, ECE `0.0038→0.0045` ([MODEL_CARD.md](research/bloodmnist/MODEL_CARD.md)) |
| Live `/imaging` ONNX inference wiring (SHA-256 verified serving + IQA abstention) | `M5.2` | `Implemented` (`Completed`) | CPU `onnxruntime` serving via `ModelRegistry` (`T=0.96592`), 8-class calibrated UI & `/history` integration |
| RBAC, AES-256-GCM field encryption, security hardening & Docker Compose polish | `v1.0.0` (Next) | `Planned` (`Next / Planned`) | Local-first hardened release boundary |
| Advanced explainability (`shap`, `mapie`), `xgboost`, `ResNet`/`EfficientNet`, `U-Net`, `Grad-CAM` | `V2.0` | `Future Research` | Documented in `docs/rfc/` |
| Multimodal fusion & longitudinal temporal modeling (Kalman filtering) | `V3.0` | `Future Research` | Documented in `docs/rfc/` |
| Literature RAG (`pgvector`) & claim-to-citation verification | `V4.0` | `Future Research` | Documented in `docs/rfc/` |
| Unified platform operations, KMS & automated key rotation | `V5.0` | `Future Research` | Documented in `docs/rfc/` |

---

## Verified Local Stack (`v0.1.0`)

All versions below match the files currently installed and locked in this repository:

| Layer | Technology | Verified Version / Source |
| --- | --- | --- |
| Backend / Research Runtime | Python + `uv` | `Python 3.12.10` (`requires-python = ">=3.11,<3.13"` in [apps/api/pyproject.toml](apps/api/pyproject.toml)) |
| API & Data Stack | FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic, `psycopg[binary]` | Locked in [apps/api/uv.lock](apps/api/uv.lock) |
| ML & Vision Stack | ONNX Runtime (CPU serving), PyTorch + Torchvision (CUDA research), scikit-learn, NumPy, Pandas, OpenCV headless, Pillow, `imagehash` | `onnxruntime 1.32.0` (`apps/api`) + `torch 2.11.0+cu128` verified on local NVIDIA GPU |
| Security & Schema | `cryptography`, `jsonschema`, `structlog`, `bandit`, `pip-audit` | Locked in [apps/api/uv.lock](apps/api/uv.lock) |
| Frontend | Next.js (App Router, Turbopack), React, TypeScript, Tailwind CSS | `Next.js 16.5.3`, `React 19.3.1`, `Tailwind CSS 4.3.3` ([apps/web/package.json](apps/web/package.json)) |
| Frontend UI & Validation | `recharts`, `lucide-react`, `zod` | Locked in [apps/web/package-lock.json](apps/web/package-lock.json) |
| Database | Native PostgreSQL (`postgresql+psycopg://`) | `PostgreSQL 18.6` (`psql`); configured via [.env.example](.env.example) |
| Container Packaging | Docker / Docker Compose | Deferred to release polish |

---

## Monorepo Overview

Only active `v0.1.0` directories are present on disk. Future `V2.0–V5.0` modules (`multimodal/`, RAG engine, `segmentation/`, `temporal/` Kalman, `k8s/`/`terraform/`) are intentionally omitted until their milestones open and are tracked in [docs/rfc/](docs/rfc/v2-explainability-and-vision-models.md).

```text
.github/          GitHub Actions CI (api-ci, web-ci) and issue/PR templates
apps/api/         FastAPI modular monolith, pure hematology/vision engines, ONNX serving, Alembic, and 83 tests (uv)
apps/web/         Next.js 16.5.3 frontend workspace: /, /cbc, /imaging, /history, /models (npm)
research/         Offline dataset prep, validation, training, and evaluation (never imported by apps/api)
models/           JSON Schema (manifest.schema.json), tracked manifests (registry/), gitignored weights (artifacts/)
configs/          Reference ranges, vision configs, and experiment manifests
docs/             Architecture, security, dataset/model governance, ADRs, and V2–V5 RFCs
infra/            Database config (Docker packaging deferred)
scripts/          Synthetic fixture and maintenance scripts
data/             Local gitignored dataset directory (only data/README.md is tracked)
```

---

## License

This repository currently includes the **GNU Affero General Public License v3.0 (`AGPL-3.0`)** in [LICENSE](LICENSE).

> **Note:** `AGPL-3.0` is the **proposed license** for OpenOnco and remains subject to formal legal and upstream dependency/dataset compatibility review before broader institutional release. See [docs/adr/002-proposed-agplv3-licensing.md](docs/adr/002-proposed-agplv3-licensing.md).

---

## Documentation Index

- **Roadmap:** [ROADMAP.md](ROADMAP.md)
- **Security Policy:** [SECURITY.md](SECURITY.md)
- **Contributing Guide:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Changelog:** [CHANGELOG.md](CHANGELOG.md)
- **Model Manifest Schema:** [models/manifest.schema.json](models/manifest.schema.json)
- **Architecture:** [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md), [docs/architecture/API_CONTRACTS.md](docs/architecture/API_CONTRACTS.md), [docs/architecture/MODEL_SERVING.md](docs/architecture/MODEL_SERVING.md), [docs/architecture/PLATFORM_EVOLUTION.md](docs/architecture/PLATFORM_EVOLUTION.md)
- **Security Specs:** [docs/security/SECURITY_ARCHITECTURE.md](docs/security/SECURITY_ARCHITECTURE.md), [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md), [docs/security/KEY_MANAGEMENT.md](docs/security/KEY_MANAGEMENT.md), [docs/security/SECURITY_TESTING.md](docs/security/SECURITY_TESTING.md)
- **Data & Model Governance:** [docs/datasets/DATA_SOURCES.md](docs/datasets/DATA_SOURCES.md), [docs/datasets/DATA_PROVENANCE_AND_LICENSING.md](docs/datasets/DATA_PROVENANCE_AND_LICENSING.md), [docs/datasets/ANONYMIZATION_SPEC.md](docs/datasets/ANONYMIZATION_SPEC.md), [docs/models/MODEL_REGISTRY_SPEC.md](docs/models/MODEL_REGISTRY_SPEC.md), [docs/models/BENCHMARKS.md](docs/models/BENCHMARKS.md)
- **Reproducibility & Validation:** [docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md), [docs/VALIDATION_AND_LEAKAGE.md](docs/VALIDATION_AND_LEAKAGE.md)
