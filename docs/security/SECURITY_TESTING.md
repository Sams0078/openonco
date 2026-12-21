# Security Testing Specification

> **Status:** `Planned` (tests implemented in `apps/api/tests/security/` and `tests/leakage/` starting `M1–M5`)

Security controls are verified through automated tests and static analysis tools already installed in `apps/api/pyproject.toml` (`pytest`, `bandit`, `pip-audit`, `ruff`, `mypy`).

---

## Automated Security Check Matrix

| Check | Target Location / Tool | Assertion | Milestone |
| --- | --- | --- | --- |
| **Static security lint** | `uv run bandit -r app` | Zero high/medium unreviewed security issues in `apps/api/app` | `M1+` |
| **Python dependency audit** | `uv run pip-audit` | Detect known CVEs in locked Python dependencies | `M1+` |
| **Frontend dependency audit** | `npm audit` (`apps/web`) | Detect known CVEs in locked JS/TS dependencies | `M1+` |
| **Import boundary check** | `apps/api/tests/security/` | Assert zero imports from `research/` inside `apps/api/app/` and zero ORM/DB imports inside `apps/api/app/engines/` | `M1` |
| **Model checksum fail-closed** | `apps/api/tests/security/` | Tampered or missing model artifact raises integrity failure and returns HTTP `503` without deserializing weights | `M1` |
| **Log redaction test** | `apps/api/tests/security/` | Capture `structlog` output on test requests and assert secrets, auth headers, and sensitive fields are redacted | `M1` |
| **Upload magic-byte & MIME test** | `apps/api/tests/security/` | Disguised non-image payload (e.g., text/script renamed `.png`) rejected with HTTP `415` | `M3` |
| **Upload size limit test** | `apps/api/tests/security/` | Payload exceeding `MAX_IMAGE_UPLOAD_MB` rejected with HTTP `413` | `M3` |
| **EXIF metadata stripping test** | `apps/api/tests/security/` | Image containing synthetic GPS/camera/comment EXIF tags has all EXIF stripped before vision processing | `M3` |
| **AES-256-GCM tamper test** | `apps/api/tests/security/` | Modifying 1 byte of `ciphertext`, `nonce`, `auth_tag`, or AAD raises decryption authentication failure | `M5` (`v1.0.0`) |
| **RBAC authorization test** | `apps/api/tests/security/` | Unauthenticated or insufficient-role requests receive `401`/`403` on protected routes | `M5` (`v1.0.0`) |
| **Data leakage guardrails** | `apps/api/tests/leakage/` | Verify subject grouping (`GroupKFold`), perceptual-hash dedup, and train-only transformer fitting | `M2–M3` |

---

## CI Integration Note

GitHub Actions workflows under `.github/workflows/` will be added in `M1` once executable application code and tests exist. No placeholder CI workflows are created in `M0`.
