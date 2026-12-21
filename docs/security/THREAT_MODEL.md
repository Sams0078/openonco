# Threat Model

> **Status:** `Planned` (controls implemented across `M1–M5`)

---

## Protected Assets

1. **Model Artifact Integrity:** Verified weights (`models/artifacts/`) and manifests (`models/registry/`).
2. **Database & Run Records:** Analysis runs, audit metadata, and (`v1.0.0`) encrypted fields.
3. **Host Workstation Integrity:** Local filesystem, Python/Node runtimes, and GPU environment.
4. **Scientific & Clinical Safety Boundaries:** Honest research-only framing and leakage-free evaluation.

---

## Threat Matrix

| Threat | Impact | Planned Mitigation | Milestone |
| --- | --- | --- | --- |
| **Disguised / malicious file uploads** (polyglot, wrong MIME, decompression bomb) | Parser crash, DoS, arbitrary file handling | Strict magic-byte verification, `MAX_IMAGE_UPLOAD_MB` cap, Pillow max pixel bounds, safe re-encoding via Pillow/OpenCV headless | `v0.1.0` (`M3`) |
| **EXIF / DICOM / PII metadata leakage** in uploaded images | Unintended disclosure of device, location, or patient metadata | In-memory EXIF/metadata stripping before IQA/inference; never persist raw uploads in DB | `v0.1.0` (`M3`) |
| **Corrupted or tampered model weights** (supply-chain or local disk tampering) | Malicious deserialization (e.g., pickle/torch), silent wrong predictions | Mandatory SHA-256 verification against Git-tracked manifest before loading; fail-closed (`503`) on mismatch | `v0.1.0` (`M1`) |
| **Database tampering / unauthorized local access** | Altered run history or exposed sensitive fields | Local RBAC + AES-256-GCM authenticated encryption (`key_version`, auth tag verification) | `v1.0.0` (`M5`) |
| **Training/test data leakage** (patient overlap, duplicate crops, fit-on-all scaling) | Inflated offline metrics and misleading research claims | Mandatory `GroupKFold` by subject, `imagehash` duplicate checks, train-fold-only transformers, automated `tests/leakage/` | `v0.1.0` (`M2–M3`) |
| **Sensitive data in application logs** | Secrets or input payloads leaked to console/log files | `structlog` redaction processor + automated log redaction test | `v0.1.0` (`M1`) |
| **Clinical misuse / over-reliance** | Harm if research output is treated as clinical diagnosis | Mandatory `research_only: true`, non-removable disclaimer, explicit `warnings[]`/`limitations[]`, abstention on IQA failure | `v0.1.0` (`M1–M4`) |
| **Vulnerable third-party dependencies** | Known CVEs in Python or JS packages | Locked dependency files (`uv.lock`, `package-lock.json`), `pip-audit`, `bandit`, `npm audit` | `v0.1.0` (`M1+`) |

---

## Explicit Out-of-Scope Risks (for `v0.1.0` / `v1.0.0`)

- **Compromised host OS / root attacker:** Local-first software cannot defend against an attacker with administrative control over the workstation running the process.
- **Multi-tenant cloud SaaS / HIPAA-certified hosting:** OpenOnco `v0.1.0–v1.0.0` is not designed or certified for multi-tenant clinical production hosting.
- **Adversarial clinical slide manipulation:** Defenses against crafted adversarial microscopy perturbations are deferred to future research.
