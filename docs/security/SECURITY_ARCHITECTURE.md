# Security Architecture

> **Status:** `Planned` (`M1–M3` baseline upload/integrity controls; `M5` / `v1.0.0` RBAC and field encryption)

OpenOnco is designed as a **local-first** research platform. No inference payloads, images, or database records are transmitted to external cloud APIs.

---

## Trust Zones

```text
[Zone 1: Local Client Browser]
  Next.js 16.5.3 (apps/web) — untrusted input boundary
        |
        v  (CORS restricted via ALLOWED_ORIGINS; size & MIME checks)
[Zone 2: FastAPI Application Boundary]
  apps/api/app/api/, security/, services/
  - Demo mode (v0.1.0, non-PHI) vs RBAC auth (v1.0.0)
  - Upload validation (magic bytes, MAX_IMAGE_UPLOAD_MB)
  - EXIF / DICOM metadata stripping
  - Structured log redaction
        |
        +---> [Zone 3: Persistence Layer (db/)]
        |       PostgreSQL 18.6 (or dev SQLite)
        |       - Anonymized run records & audit logs
        |       - v1.0.0: AES-256-GCM field encryption (key_version)
        |       - NO raw uploaded images stored inside PostgreSQL
        |
        +---> [Zone 4: Anonymized ML Inference Layer (engines/, registry/)]
                - Receives only anonymized feature vectors / sanitized tensors
                - Zero ORM / DB session access
                - SHA-256 checksum-verified artifacts only (fail-closed)
```

---

## Operating Modes

1. **Demo / Research Dev Mode (`v0.1.0`, `M1–M4`):**
   - Strictly for **synthetic or public anonymized research data** (`SYNTHETIC_DEMO`, public datasets).
   - No real patient data or PHI permitted.
   - Enforces upload validation, EXIF stripping, SHA-256 model checks, and log redaction.
2. **Hardened Local Mode (`v1.0.0`, `M5`):**
   - Adds local Role-Based Access Control (RBAC) via `/api/v1/auth/*`.
   - Enables application-level **AES-256-GCM** encryption for sensitive fields (with explicit `key_version` metadata) using `cryptography`.
   - Enforces audit trail recording for analysis runs and model registry changes.

---

## Core Data Protection Invariants

- **In-Process Anonymization Boundary:** Direct identifiers are stripped before data enters `apps/api/app/engines/`. Engines operate only on `subject_ref` (opaque reference) and coarse demographic buckets (see [docs/datasets/ANONYMIZATION_SPEC.md](../datasets/ANONYMIZATION_SPEC.md)).
- **No Raw Image Storage in PostgreSQL:** Uploaded microscopy/smear images are validated, stripped of EXIF/metadata in memory, processed for IQA/inference, and discarded (or optionally written only to a local ephemeral directory if explicitly configured for debugging—never stored as raw blobs in PostgreSQL).
- **Structured Log Redaction:** `structlog` processors redact authorization headers, secret environment values, raw upload bytes, and any sensitive request fields before emission.
- **Checksum-Verified Model Loading:** Artifacts in `models/artifacts/` are verified against `artifact_sha256` in `models/registry/*.manifest.json` before deserialization.
