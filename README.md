# OpenOnco

OpenOnco is an open-source, local-first research platform for blood-cancer screening research across complete blood count (CBC) hematology data and peripheral blood-smear imaging.

> **Research-Only & No-PHI Disclaimer**
>
> OpenOnco is **research software only**. It is **not** a medical device, is **not** cleared or approved for clinical diagnosis, triage, or treatment decisions, and must **never** be used as a substitute for qualified hematology or oncology evaluation.
>
> **Do not upload, commit, or share real patient data, Protected Health Information (PHI), or Personally Identifiable Information (PII)** in this repository, issues, pull requests, screenshots, or local test fixtures.

---

## Current Status Matrix

OpenOnco tracks progress using a five-label status taxonomy:

- **`Implemented`** — Present and verified in the repository today.
- **`In Development`** — Actively being authored in the current milestone.
- **`Planned`** — Scoped for an upcoming milestone (`v0.1.0` or `v1.0.0`).
- **`Experimental`** — Research prototype work requiring offline validation before serving.
- **`Future Research`** — Scoped to `V2.0–V5.0` RFCs; no source code or empty folders on disk.

| Area | Target Milestone | Status | Notes |
| --- | --- | --- | --- |
| Repository skeleton, hygiene files, proposed `AGPL-3.0` license | `v0.1.0` (Bootstrap) | `Implemented` | Commit `59c97d4` |
| Backend & offline research Python environment (`apps/api`, `uv`) | `v0.1.0` (Bootstrap) | `Implemented` | Python `3.12.10`, PyTorch `2.11.0+cu128` |
| Clean Next.js frontend starter scaffold (`apps/web`) | `v0.1.0` (Bootstrap) | `Implemented` | Next.js `16.5.3` (Turbopack), `recharts`, `lucide-react`, `zod` |
| Foundation documentation, manifest schema, ADRs, RFCs, templates | `v0.1.0` (`M0`) | `In Development` | Current milestone |
| FastAPI modular monolith core, DB layer, manifest registry | `v0.1.0` (`M1`) | `Planned` | No application source code yet |
| Hematology CBC analysis & baseline abnormality engine | `v0.1.0` (`M2`) | `Planned` | Basic scikit-learn feature importance (`shap` deferred to V2.0) |
| Vision blood-smear IQA, preprocessing & baseline classifier | `v0.1.0` (`M3`) | `Planned` | Single-cell baseline; offline evaluation required |
| Web UI integration, end-to-end tests & Docker Compose polish | `v0.1.0` (`M4`) | `Planned` | Dockerfiles / Docker Compose deferred until M4 |
| RBAC, AES-256-GCM field encryption & security hardening | `v1.0.0` (`M5`) | `Planned` | Production-style local-first security boundary |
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
| API & Data Stack | FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, Alembic, `psycopg[binary]` | Locked in [apps/api/uv.lock](apps/api/uv.lock) |
| ML & Vision Stack | PyTorch + Torchvision (CUDA), scikit-learn, NumPy, Pandas, OpenCV headless, Pillow, `imagehash` | `torch 2.11.0+cu128` verified on local NVIDIA GPU |
| Security & Schema | `cryptography`, `jsonschema`, `structlog`, `bandit`, `pip-audit` | Locked in [apps/api/uv.lock](apps/api/uv.lock) |
| Frontend | Next.js (App Router, Turbopack), React, TypeScript, Tailwind CSS | `Next.js 16.5.3`, `React 19.3.1`, `Tailwind CSS 4.3.3` ([apps/web/package.json](apps/web/package.json)) |
| Frontend UI & Validation | `recharts`, `lucide-react`, `zod` | Locked in [apps/web/package-lock.json](apps/web/package-lock.json) |
| Database (Dev) | Native PostgreSQL client / configurable `DATABASE_URL` | `PostgreSQL 18.6` (`psql`); temporary SQLite also supported via [.env.example](.env.example) |
| Container Packaging | Docker / Docker Compose | **Deferred to `v0.1.0` release polish (`M4`)** |

---

## Monorepo Overview

Only active `v0.1.0` directories are present on disk. Future `V2.0–V5.0` modules (`multimodal/`, RAG engine, `segmentation/`, `temporal/` Kalman, `k8s/`/`terraform/`) are intentionally omitted until their milestones open and are tracked in [docs/rfc/](docs/rfc/v2-explainability-and-vision-models.md).

```text
.github/          Issue and pull request templates
apps/api/         FastAPI modular monolith, inference engines, and test suites (uv)
apps/web/         Next.js 16.5.3 frontend workspace (npm)
research/         Offline dataset prep, validation, training, and evaluation (never imported by apps/api)
models/           JSON Schema (manifest.schema.json), tracked manifests (registry/), gitignored weights (artifacts/)
configs/          Reference ranges, vision configs, and experiment manifests
docs/             Architecture, security, dataset/model governance, ADRs, and V2–V5 RFCs
infra/            Database config (Docker packaging deferred to M4)
scripts/          Synthetic fixture and maintenance scripts
data/             Local gitignored dataset directory (only data/README.md is tracked)
```

Empty directories are intentionally left without `.gitkeep` placeholders until real files land in `M1–M4`.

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
