# Platform Evolution (`V1.0 – V5.0`)

> **Status:** `Planned` (`V1.0`) / `Future Research` (`V2.0–V5.0`)

OpenOnco intentionally starts as a single deployable **FastAPI modular monolith** (`apps/api`) paired with a **Next.js `16.5.3`** web client (`apps/web`). Premature microservices add operational overhead, serialization complexity, and failure modes that slow down early scientific iteration.

---

## Evolution Path

| Version | Architectural Shape | Key Additions |
| --- | --- | --- |
| **`v0.1.0` (`M0–M4`)** | Modular monolith (`apps/api` + `apps/web`), local DB (`PostgreSQL 18.6` or SQLite), Docker Compose at `M4` | Manifest registry, hematology CBC baseline, vision single-cell baseline, UI views |
| **`v1.0.0` (`M5`)** | Hardened modular monolith | Local RBAC, AES-256-GCM field encryption, security test suite, audit logging |
| **`V2.0`** | Modular monolith with extended engine plugins | `shap`, `mapie` conformal bounds, `xgboost`, `ResNet`/`EfficientNet`, `U-Net`, `Grad-CAM` |
| **`V3.0`** | Modular monolith (or optional async job queue) | Multimodal CBC + vision fusion, longitudinal Kalman trend filtering |
| **`V4.0`** | Modular monolith + vector index evaluation | Literature RAG (`pgvector` evaluation), DOI/PMID verification, citation gating |
| **`V5.0`** | Modular monolith or selective worker extraction | External KMS, automated key rotation, optional isolated inference/RAG workers |

---

## Concrete Criteria for Extracting a Worker or Service

OpenOnco will **not** split `apps/api` into separate services unless at least one of the following measurable operational triggers occurs:

1. **GPU Contention:** Concurrent vision or segmentation inference blocks API request threads or exceeds single-process VRAM management (`6141 MiB` on local RTX 4050 class GPUs), requiring a dedicated GPU worker queue.
2. **Memory Footprint Isolation:** Large vision/segmentation models or future embedding models cause worker RSS memory to destabilize lightweight CRUD/auth endpoints.
3. **RAG / Indexing Throughput (`V4.0+`):** Background literature ingestion, retraction checks, or vector indexing creates sustained CPU/I/O contention with interactive API traffic.

Because `apps/api/app/engines/` and `apps/api/app/inference/` already communicate through strict anonymized schemas and never touch ORM tables directly, extracting a worker later requires changing only the transport adapter, not the domain engines.
