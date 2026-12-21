# Anonymization Specification

> **Status:** `Planned` (`M1–M3` in-process boundary implementation)

OpenOnco enforces an **in-process anonymization boundary** so direct personal identifiers and raw file metadata never enter ML engines (`apps/api/app/engines/`), logs, or offline evaluation outputs.

---

## Identifier & Demographic Handling

| Field | Permitted Form Across Engine Boundary | Prohibited Form |
| --- | --- | --- |
| **Subject Identifier** | Opaque `subject_ref` (random UUID or non-reversible local pseudonym) | Patient name, MRN, national ID, email, phone number, address |
| **Age** | Coarse age bucket (e.g., `18-29`, `30-39`, ..., `80+`) or coarse integer age capped at `89+` | Exact date of birth (`DOB`) |
| **Sex** | Canonical biological sex code for reference ranges (`female`, `male`, `unknown`) | Unstructured free-text identity notes |
| **Timestamps** | Analysis run UTC timestamp (`created_at`) or relative day offsets (for future `V3.0` longitudinal trends) | Admission/visit dates tied to direct identifiers |

---

## Image Metadata Scrubbing (EXIF / DICOM)

Before any uploaded image enters `apps/api/app/engines/vision/`:

1. Validate file size against `MAX_IMAGE_UPLOAD_MB` and verify magic bytes (`PNG`, `JPEG`, `TIFF` as configured).
2. Decode pixel data into memory using Pillow / OpenCV headless and re-instantiate a clean pixel buffer **dropping all EXIF, IPTC, XMP, ICC comments, and embedded text chunks**.
3. If DICOM support is evaluated in a future milestone, all DICOM patient/institution/study header tags must be stripped prior to pixel extraction.
4. Raw uploaded image bytes are **never** stored in PostgreSQL and **never** written to application logs.

---

## No-PHI Enforcement Rules

- **`v0.1.0` (`M0–M4`):** Demo and research development mode only. Users and contributors must **never** submit real patient data or PHI.
- **Automated Verification:** `apps/api/tests/security/` will verify EXIF removal on synthetic tagged images and assert that `apps/api/app/engines/` cannot import ORM tables (see [SECURITY_TESTING.md](../security/SECURITY_TESTING.md)).
