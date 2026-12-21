# OpenOnco System Architecture

> **Status:** `Planned` (`M1–M4` implementation; `M0` design specification)

OpenOnco uses a **local-first modular monolith** architecture built on **FastAPI** (`Python 3.12.10`) and **Next.js `16.5.3`** (App Router, Turbopack). This keeps deployment simple for local research workstations while enforcing strict internal module boundaries.

---

## High-Level Topology

```text
+-------------------------------------------------------------------+
|  Browser UI — Next.js 16.5.3 (apps/web)              [Implemented |
|  Starter scaffold only; domain pages Planned M4]       starter]   |
+---------------------------------+---------------------------------+
                                  | HTTP / JSON + multipart upload
                                  v
+-------------------------------------------------------------------+
|  FastAPI Modular Monolith (apps/api/app/)              [Planned]  |
|                                                                   |
|  +-----------------------+    +--------------------------------+  |
|  | API & Auth Layer      |    | Database & Persistence         |  |
|  | api/v1/, schemas/,    |--->| db/ (SQLAlchemy + Alembic)     |  |
|  | security/, services/  |    | DATABASE_URL: PostgreSQL 18.6  |  |
|  +-----------+-----------+    | or temporary SQLite            |  |
|              |                +--------------------------------+  |
|              | In-process Anonymization Boundary                  |
|              | (strips direct identifiers, EXIF/DICOM metadata)   |
|              v                                                    |
|  +-----------------------+    +--------------------------------+  |
|  | Inference & Registry  |--->| Model Manifests & Artifacts    |  |
|  | registry/, inference/ |    | models/registry/*.manifest.json|  |
|  +-----------+-----------+    | models/artifacts/* (SHA-256)   |  |
|              |                +--------------------------------+  |
|              v                                                    |
|  +-------------------------------------------------------------+  |
|  | Domain ML Engines (apps/api/app/engines/)        [Planned]  |  |
|  |  - hematology/ (cbc_analysis, features, abnormality,        |  |
|  |                 explain [sklearn importance], inference)    |  |
|  |  - vision/     (quality [IQA], preprocessing, inference)    |  |
|  +-------------------------------------------------------------+  |
+-------------------------------------------------------------------+

=========== STRICT IMPORT BOUNDARY (NO RUNTIME IMPORTS) ============

+-------------------------------------------------------------------+
|  Offline Research Workspace (research/)                [Planned]  |
|  datasets/, validation/, training/, evaluation/, registry/,       |
|  experiments/                                                     |
|  Produces: models/registry/*.manifest.json + models/artifacts/*   |
+-------------------------------------------------------------------+
```

---

## Three-Way Separation of Concerns

1. **Application & Persistence Layer (`apps/api/app/api/`, `services/`, `db/`, `security/`):**
   - Handles request validation, file upload safety (magic-byte checks, size limits, EXIF stripping), run persistence, and (`v1.0.0`) RBAC + AES-256-GCM field encryption.
2. **ML Inference Engines (`apps/api/app/engines/`, `registry/`, `inference/`):**
   - Stateless scoring modules for `hematology` and `vision`.
   - Must **never** import SQLAlchemy ORM models, database sessions, or patient identity schemas.
   - Receive only anonymized feature payloads or sanitized pixel tensors across the in-process anonymization boundary.
3. **Offline Research Pipeline (`research/`):**
   - Owns dataset ingestion, leakage-safe splitting (`GroupKFold`, perceptual-hash dedup), model training (`PyTorch 2.11.0+cu128`, `scikit-learn`), evaluation reports, and manifest generation.
   - **`apps/api` must never import from `research/`.** The sole handoff contract is a validated JSON manifest in `models/registry/` plus its SHA-256-verified artifact in `models/artifacts/`.

---

## Database & Packaging Strategy

- **Database (`M1+`):** `DATABASE_URL` is configured via `.env` (see [.env.example](../../.env.example)). Native **PostgreSQL `18.6`** is available on the host; temporary SQLite may also be used during early local development. Avoid Postgres-only column types in early prototypes until schema requirements stabilize.
- **Container Packaging:** Dockerfiles and Docker Compose are **deferred to `v0.1.0` release polish (`M4`)**.

---

## Component Status Summary

| Component | Path | Status |
| --- | --- | --- |
| Python `3.12.10` + `uv` environment & `torch 2.11.0+cu128` | `apps/api/pyproject.toml`, `apps/api/uv.lock` | `Implemented` |
| Clean `Next.js 16.5.3` starter scaffold | `apps/web/` | `Implemented` |
| API routes, services, DB migrations, manifest loader | `apps/api/app/` | `Planned` (`M1`) |
| Hematology CBC baseline engine | `apps/api/app/engines/hematology/` | `Planned` (`M2`) |
| Vision IQA & single-cell baseline engine | `apps/api/app/engines/vision/` | `Planned` (`M3`) |
| Domain web UI & Docker Compose packaging | `apps/web/src/`, `infra/docker/` | `Planned` (`M4`) |
| RBAC & AES-256-GCM field encryption | `apps/api/app/security/` | `Planned` (`M5` / `v1.0.0`) |
| `V2.0–V5.0` engines (SHAP, MAPIE, Multimodal, Kalman, RAG) | `docs/rfc/` | `Future Research` |
