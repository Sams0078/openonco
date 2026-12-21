# OpenOnco Roadmap (`V1.0 – V5.0`)

OpenOnco follows a staged delivery plan separating a lean, verifiable **`v0.1.0` working research prototype** (`M0–M4`) and hardened **`v1.0.0` Core Intelligence** (`M5`) from future **`V2.0–V5.0`** research milestones.

All statuses use the repository taxonomy: `Implemented`, `In Development`, `Planned`, `Experimental`, `Future Research`.

---

## `V1.0` — Core Intelligence

### `v0.1.0` Working Research Prototype (`M0–M4`)

| Milestone | Scope | Verification Gate | Status |
| --- | --- | --- | --- |
| **Bootstrap** | Monorepo skeleton, `.gitignore`, `.editorconfig`, `.env.example`, `uv` Python `3.12.10` + `torch 2.11.0+cu128` env, clean `Next.js 16.5.3` starter | `uv sync`, PyTorch CUDA check, `tsc`, `eslint`, `next build`, clean `git status` | `Implemented` |
| **M0: Foundation Docs & Contracts** | Root governance (`README`, `ROADMAP`, `SECURITY`, `CONTRIBUTING`, `CHANGELOG`), architecture & security specs, 6 ADRs, `models/manifest.schema.json`, dataset/model governance, V2–V5 RFCs, GitHub templates | JSON Schema Draft 2020-12 validation, internal link audit, zero fabricated metrics, `LICENSE` untouched | `In Development` |
| **M1: API Core, DB & Model Registry** | FastAPI app skeleton, settings (`DATABASE_URL` supporting native PostgreSQL `18.6` or SQLite), Alembic setup, health/model/run endpoints, manifest loader with SHA-256 verification and fail-closed startup | Unit, contract, and security boundary tests pass (`pytest`, `ruff`, `mypy`, `bandit`); `apps/api` imports zero code from `research/` | `Planned` |
| **M2: Hematology CBC Engine** | Unit-validated CBC schema, derived ratios, reference-range configs (literature-cited drafts), offline NHANES / audited cohort baseline training, scikit-learn basic feature importance (`shap` deferred to V2.0), `/cbc/analyze` serving | Subject-grouped CV (`GroupKFold`), leakage tests pass, real metrics logged in [docs/models/BENCHMARKS.md](docs/models/BENCHMARKS.md) with commit SHA & dataset hash | `Planned` |
| **M3: Vision Blood-Smear Engine** | Image upload validation (magic bytes, size limits, EXIF stripping), image quality assessment (IQA), preprocessing, offline single-cell baseline training (`C-NMC 2019` primary candidate pending license verification), `/imaging/analyze` serving | Perceptual-hash (`imagehash`) duplicate check, subject-grouped split verification, real offline metrics & manifest SHA-256 recorded | `Planned` |
| **M4: Web UI Integration & Release Polish** | Next.js `16.5.3` views for CBC analysis, smear upload/IQA, model cards, and run history; end-to-end integration tests; deferred **Dockerfiles & Docker Compose** packaging | Full `pytest` + `tsc` + `eslint` + `next build` pass; reproducible local container spin-up | `Planned` |

### `v1.0.0` Hardened Core (`M5`)

| Milestone | Scope | Verification Gate | Status |
| --- | --- | --- | --- |
| **M5: Security & Operational Hardening** | Local RBAC authentication (`/auth/*`), AES-256-GCM application-level field encryption (`key_version`), audit logging with strict PII redaction, automated security test suite (`pip-audit`, `bandit`, tamper/EXIF/upload tests), formal `AGPL-3.0` legal/compatibility review | All `apps/api/tests/security/` and `tests/leakage/` checks green; threat model controls verified | `Planned` |

---

## `V2.0 – V5.0` — Future Research Milestones

No source code or empty directories exist on disk for `V2.0–V5.0`. Design notes are maintained in `docs/rfc/`.

| Release | Theme | Planned Research Areas | RFC | Status |
| --- | --- | --- | --- | --- |
| **V2.0** | Advanced AI & Explainability | `shap` explanations, `mapie` conformal prediction bounds, `xgboost` / gradient-boosted ensembles, `ResNet`/`EfficientNet` backbones, `U-Net` cell segmentation, `Grad-CAM` saliency benchmarking | [docs/rfc/v2-explainability-and-vision-models.md](docs/rfc/v2-explainability-and-vision-models.md) | `Future Research` |
| **V3.0** | Multimodal Intelligence | Late/intermediate fusion of CBC + smear representations, longitudinal trend filtering and Kalman state-space modeling across serial lab visits | [docs/rfc/v3-multimodal-and-temporal.md](docs/rfc/v3-multimodal-and-temporal.md) | `Future Research` |
| **V4.0** | Medical Research Intelligence | Literature RAG with `pgvector` evaluation, DOI/PMID provenance gating, retraction checks, claim-to-passage citation verification, `INSUFFICIENT_EVIDENCE` abstention | [docs/rfc/v4-medical-rag-and-verification.md](docs/rfc/v4-medical-rag-and-verification.md) | `Future Research` |
| **V5.0** | Unified Open Research Platform | Multi-node / optional worker extraction (only if workload criteria are met), external KMS integration, automated encryption key rotation, federated/collaborative benchmark registry | [docs/rfc/v5-unified-platform-and-operations.md](docs/rfc/v5-unified-platform-and-operations.md) | `Future Research` |
