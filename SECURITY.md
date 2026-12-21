# Security Policy

## Reporting a Vulnerability

Please report suspected security vulnerabilities privately using **GitHub Security Advisories / Private Vulnerability Reporting** on this repository (`https://github.com/Sams0078/openonco/security/advisories`).

- Do **not** open public GitHub issues for unpatched security vulnerabilities.
- Include reproduction steps, affected component (`apps/api`, `apps/web`, `models/`, or dependencies), and potential impact.
- Do **not** attach real patient data, credentials, or private keys to any advisory.

---

## Strict No-PHI & No-Real-Patient-Data Policy

OpenOnco is a **research-only** software project.

- **Never** commit, upload, or paste Protected Health Information (PHI), Personally Identifiable Information (PII), hospital identifiers, or real patient lab/microscopy records in issues, pull requests, screenshots, logs, datasets, or test fixtures.
- Raw public datasets stay local and gitignored under `data/`.
- Any synthetic fixtures placed in `scripts/` or `tests/` must be clearly labeled `SYNTHETIC_DEMO` and contain no real individual data.

---

## Planned Security Boundaries

Security controls are phased across `v0.1.0` (`M1–M4`) and `v1.0.0` (`M5`). See [docs/security/SECURITY_ARCHITECTURE.md](docs/security/SECURITY_ARCHITECTURE.md) and [docs/security/THREAT_MODEL.md](docs/security/THREAT_MODEL.md) for details.

| Control | Target Milestone | Status |
| --- | --- | --- |
| Local-first storage (no external telemetry or cloud inference) | `v0.1.0` (`M1`) | `Planned` |
| Upload validation (magic-byte checks, strict size limits, EXIF/metadata stripping) | `v0.1.0` (`M3`) | `Planned` |
| SHA-256 checksum verification & fail-closed model loading | `v0.1.0` (`M1`) | `Planned` |
| Structured log redaction (no raw payloads, secrets, or sensitive fields) | `v0.1.0` (`M1`) | `Planned` |
| Demo mode (non-PHI local testing) vs RBAC authentication | `v1.0.0` (`M5`) | `Planned` |
| Application-level AES-256-GCM field encryption (`key_version`) | `v1.0.0` (`M5`) | `Planned` |
| Static/dependency scanning (`bandit`, `pip-audit`, automated security tests) | `v0.1.0`–`v1.0.0` | `Planned` |
| External KMS & automated key rotation | `V5.0` | `Future Research` |
