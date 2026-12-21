# ADR-003: In-Process Anonymization Boundary

- **Status:** Accepted (`Planned` implementation in `M1–M3`)
- **Date:** 2026-12-21

## Context
Even in a local-first modular monolith, mixing direct identifiers, raw image metadata (EXIF/DICOM), or ORM database sessions into ML inference code increases the risk of accidental metadata leakage into logs, serialized artifacts, or model features.

## Decision
Enforce an **in-process anonymization boundary** between `apps/api/app/services/` and `apps/api/app/engines/`:
- Direct identifiers are stripped before invoking any ML engine; engines receive only an opaque `subject_ref`, coarse age/sex buckets, unit-normalized CBC values, or EXIF-stripped pixel tensors.
- Modules under `apps/api/app/engines/` are forbidden from importing SQLAlchemy models or database sessions.
- Enforce this boundary automatically in `apps/api/tests/security/`.

## Consequences
- **Positive:** Reduces blast radius for accidental PII/EXIF leaks, simplifies deterministic engine unit tests, and makes future worker extraction straightforward.
- **Negative / Trade-offs:** Adds an explicit schema mapping step between service DTOs and engine inputs.
