# API Contracts

> **Status:** `Planned` (`M1–M3` for `v0.1.0` routes; `M5` for `v1.0.0` auth routes)

All endpoints are served under `/api/v1` by the FastAPI modular monolith (`apps/api`).

---

## Endpoint Inventory

| Method | Path | Milestone | Status | Purpose |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/health` | `v0.1.0` (`M1`) | `Planned` | Service liveness, DB connectivity, loaded model registry status |
| `GET` | `/api/v1/models` | `v0.1.0` (`M1`) | `Planned` | List registered model manifests with status and metadata |
| `GET` | `/api/v1/models/{model_id}` | `v0.1.0` (`M1`) | `Planned` | Retrieve full manifest metadata and intended-use details for one model |
| `POST` | `/api/v1/cbc/analyze` | `v0.1.0` (`M2`) | `Planned` | Validate unit-explicit CBC panel, compute derived ratios, run hematology baseline |
| `POST` | `/api/v1/imaging/analyze` | `v0.1.0` (`M3`) | `Planned` | Validate image upload, strip EXIF, run IQA + vision baseline classifier |
| `GET` | `/api/v1/runs` | `v0.1.0` (`M1`) | `Planned` | List persisted analysis run summaries (anonymized `subject_ref` only) |
| `GET` | `/api/v1/runs/{run_id}` | `v0.1.0` (`M1`) | `Planned` | Fetch a single persisted `PredictionEnvelope` and audit metadata |
| `POST` | `/api/v1/auth/login` | `v1.0.0` (`M5`) | `Planned` | Local RBAC authentication token issuance |
| `POST` | `/api/v1/auth/logout` | `v1.0.0` (`M5`) | `Planned` | Token revocation / session termination |
| `GET` | `/api/v1/auth/me` | `v1.0.0` (`M5`) | `Planned` | Current authenticated user role and permissions |

---

## Standard `PredictionEnvelope` Contract

Every inference endpoint (`/cbc/analyze`, `/imaging/analyze`) returns a consistent `PredictionEnvelope` JSON payload. Numeric values below are illustrative structural placeholders only (`TBD` until `M2/M3` runs):

```json
{
  "run_id": "00000000-0000-0000-0000-000000000000",
  "created_at": "2026-01-01T00:00:00Z",
  "research_only": true,
  "disclaimer": "Research software only. Not for clinical diagnosis, triage, or treatment decisions.",
  "engine": "hematology",
  "status": "completed",
  "model": {
    "model_id": "hematology-baseline-v0.1.0",
    "version": "0.1.0",
    "status": "experimental",
    "artifact_sha256": "0000000000000000000000000000000000000000000000000000000000000000"
  },
  "result": {
    "summary": "TBD (populated by M2/M3 engine)",
    "scores": {},
    "feature_importance": {}
  },
  "warnings": [
    "Experimental research model; not clinically validated."
  ],
  "limitations": [
    "Single-snapshot input; does not account for longitudinal lab history or clinical presentation."
  ]
}
```

Required invariants:
- `research_only` is **always** `true` and cannot be disabled via request parameters.
- `warnings` and `limitations` are always arrays (never omitted).
- `model` always identifies the exact manifest `model_id`, `version`, `status`, and verified `artifact_sha256`.

---

## Explicit Unit Requirements (CBC Inputs)

`/api/v1/cbc/analyze` rejects unitless lab values. Every CBC analyte must specify or conform to explicit canonical units (exact mapping table finalized in `configs/reference_ranges/` during `M2`):

- WBC, Neutrophils, Lymphocytes, Monocytes, Eosinophils, Basophils: `10^9/L` (or explicit unit string converted deterministically)
- RBC: `10^12/L`
- Hemoglobin (HGB): `g/dL` (or `g/L` with explicit conversion)
- Hematocrit (HCT): `%` (or `L/L` with explicit conversion)
- Platelets (PLT): `10^9/L`
- MCV: `fL`, MCH: `pg`, MCHC: `g/dL`, RDW: `%`

Ambiguous or unsupported unit strings return HTTP `422 Unprocessable Entity`.

---

## Standard Error Status Codes

| HTTP Status | Meaning | Example Trigger |
| --- | --- | --- |
| `400 Bad Request` | Malformed request or failed domain precondition | Corrupted image stream, failed IQA hard gate |
| `413 Content Too Large` | Upload exceeds `MAX_IMAGE_UPLOAD_MB` | Oversized microscopy image upload |
| `415 Unsupported Media Type` | Disallowed MIME type or failed magic-byte check | Non-image file renamed with `.png`/`.jpg` extension |
| `422 Unprocessable Entity` | Schema or unit validation failure | Missing CBC units, negative analyte count, out-of-range age bucket |
| `503 Service Unavailable` | Fail-closed model or dependency error | Missing model artifact, SHA-256 mismatch, DB unavailable |
