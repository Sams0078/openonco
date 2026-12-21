# ADR-006: PostgreSQL and `pgvector` Strategy

- **Status:** Accepted (`Implemented` `.env.example` configurability; `Planned` `M1` / `M4` / `V4.0`)
- **Date:** 2026-12-21

## Context
OpenOnco needs durable local persistence for analysis runs, model registry mirrors, and (`v1.0.0`) audit logs and encrypted fields, while avoiding heavy container prerequisites during early `v0.1.0` prototyping.

## Decision
- Keep `DATABASE_URL` configurable via `.env` (using SQLAlchemy + Alembic + `psycopg[binary]`).
- Support native **PostgreSQL `18.6`** (already installed on the local workstation) or temporary local SQLite for early `M1–M3` development; avoid hardcoding Postgres-only column types until schema contracts stabilize.
- Defer Dockerfiles and **Docker Compose** PostgreSQL packaging to **`v0.1.0` release polish (`M4`)**.
- Defer **`pgvector`** evaluation for literature embeddings to **`V4.0`** (see [v4-medical-rag-and-verification.md](../rfc/v4-medical-rag-and-verification.md)).

## Consequences
- **Positive:** Zero Docker blocker during `M0–M3`, clean migration path to PostgreSQL `18.6`, and no premature vector DB infrastructure.
- **Negative / Trade-offs:** Early SQLAlchemy models must remain portable across SQLite and PostgreSQL until PostgreSQL becomes the primary containerized dev/prod target in `M4–M5`.
