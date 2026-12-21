# Model Serving Architecture

> **Status:** `Planned` (`M1` registry loader; `M2` hematology inference; `M3` vision inference)

OpenOnco separates offline training (`research/`) from online serving (`apps/api/app/registry/` and `apps/api/app/inference/`). The API never trains models or reads raw dataset directories.

---

## Abstract Inference Interface

Each engine implements a common internal runner contract inside `apps/api/app/inference/`:

- **`load(manifest)`** — Verifies manifest schema, confirms artifact file existence under `MODEL_ARTIFACTS_DIR`, validates SHA-256 digest, and loads weights + optional preprocessor onto the selected device.
- **`validate_input(payload)`** — Enforces domain invariants (unit-normalized CBC features or sanitized image tensor + IQA result) before inference.
- **`predict(payload)`** — Executes deterministic inference (`torch.no_grad()` / `eval()` for PyTorch models) and returns structured scores, basic feature importance (hematology `v0.1.0`), and engine-specific warnings.
- **`health()`** — Reports loaded `model_id`, `version`, device (`cuda` or `cpu`), and verification status.

---

## Manifest Lookup & SHA-256 Verification

1. On startup (or explicit registry reload), `apps/api/app/registry/` scans `MODEL_REGISTRY_DIR` (`models/registry/`).
2. Every `*.manifest.json` file is validated against [models/manifest.schema.json](../../models/manifest.schema.json) using `jsonschema` (`Draft202012Validator`).
3. Before loading any binary artifact (`.pt`, `.pth`, `.joblib`, `.onnx`) from `MODEL_ARTIFACTS_DIR` (`models/artifacts/`), the loader computes its SHA-256 digest and compares it against `artifact_sha256` (and `preprocessor_sha256` if present).

---

## Fail-Closed Policy

OpenOnco **fails closed** on any artifact integrity error:

- Missing artifact file → model marked unavailable; inference endpoint returns `503 Service Unavailable`.
- SHA-256 checksum mismatch → artifact is **never** deserialized or executed; error logged (redacted) and endpoint returns `503 Service Unavailable`.
- Invalid manifest JSON or schema violation → manifest rejected at load time.
- Unregistered artifact files sitting in `models/artifacts/` without a valid manifest are ignored.

---

## Device Selection (CPU / CUDA)

- PyTorch inference (`apps/api/app/engines/vision/`) checks `torch.cuda.is_available()` at load time.
- On the current development workstation (`NVIDIA GeForce RTX 4050 Laptop GPU`, `torch 2.11.0+cu128`), vision models can run on `cuda:0` with automatic fallback to `cpu` on CPU-only hosts.
- Hematology tabular baselines (`scikit-learn`) execute on CPU.
- Active device selection is surfaced in `/api/v1/health` and run metadata.
