# ADR-001: Modular Monolith with FastAPI (`apps/api`)

- **Status:** Accepted (`Planned` implementation in `M1`)
- **Date:** 2026-12-21

## Context
OpenOnco needs a local-first backend serving CBC hematology analysis, blood-smear vision inference, model registry inspection, and run persistence for researchers on single workstations. Splitting into separate microservices early would add network serialization, distributed debugging, and multi-container orchestration overhead before core ML baselines are even validated.

## Decision
Build `apps/api` as a **FastAPI modular monolith** on `Python 3.12.10` with strict internal package boundaries:
- `api/v1/`, `core/`, `db/`, `schemas/`, `security/`, `services/` for application logic and persistence.
- `registry/`, `inference/`, and `engines/` (`hematology/`, `vision/`) for stateless ML serving.
- Pair with a clean `Next.js 16.5.3` frontend in `apps/web`.

## Consequences
- **Positive:** Simple local execution (`uv`), fast iteration, unified OpenAPI contract, straightforward integration testing.
- **Negative / Trade-offs:** Requires disciplined automated import-boundary tests so engines do not become coupled to ORM models.
- **Evolution:** A dedicated worker/service will only be extracted if measurable GPU contention, memory footprint, or `V4.0` RAG throughput criteria are met (see [PLATFORM_EVOLUTION.md](../architecture/PLATFORM_EVOLUTION.md)).
