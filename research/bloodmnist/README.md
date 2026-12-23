# BloodMNIST Offline Training, Calibration & Export Pipeline (`M5`)

> **Research-Only Notice:** This pipeline trains an **8-class normal peripheral blood cell morphology benchmark classifier** on [MedMNIST v2 BloodMNIST](https://medmnist.com/) (Acevedo et al., *Data in Brief*, 2020). It is **not** a leukemia/lymphoma/myeloma cancer detector and must **never** be used for clinical diagnosis or patient triage.

All offline ML code and dependencies are isolated inside `research/` (`research/pyproject.toml`) so `apps/api` remains lean and never imports training modules (`apps/api/tests/leakage/test_import_boundaries.py`).

---

## 1. Environment Setup

From the repository root:

```powershell
uv --directory research sync --extra dev
```

This creates `research/.venv` with `torch==2.11.0+cu128`, `torchvision`, `medmnist`, `scikit-learn`, `onnx`, `onnxscript`, `jsonschema`, and dev linters/test runners (`pytest`, `ruff`, `mypy`, `bandit`).

---

## 2. Leakage-Free Split & Calibration Guarantees

1. **Strict Official Splits (`dataset.py`):** Uses MedMNIST's official `train` (`11,959`), `val` (`1,712`), and `test` (`3,421`) splits. `train.py` loads **only** `train` and `val` — the `test` split is never loaded during training.
2. **Train-Only Statistics:** RGB channel `(mean, std)` and inverse-frequency class weights are fitted **strictly on `train`** and embedded as frozen buffers inside `BloodMnistClassifier`.
3. **Train-Only Augmentations:** Random horizontal/vertical flips and `±15°` rotations apply only to `train`; `val` and `test` use deterministic preprocessing.
4. **Validation Macro-F1 Selection (`train.py`):** Checkpoints are selected strictly by **validation macro-F1** (never test metrics).
5. **Post-Hoc Temperature Scaling (`calibration.py`, `evaluate.py`):** Scalar temperature `T > 0` is fitted via L-BFGS minimizing negative log-likelihood **strictly on `val` logits**, then evaluated **once** on held-out `test`, reporting both raw and calibrated **ECE (Expected Calibration Error)**.
6. **Self-Contained ONNX + SHA-256 Registry Manifest (`export.py`):** Exports a single-file `.onnx` graph (`external_data=False`, including normalization and calibrated temperature `T`) under `models/artifacts/vision/<model_key>/v<semver>/model.onnx` and validates its SHA-256 manifest against `models/manifest.schema.json`.

---

## 3. Commands

Run all commands from `research/` (or pass `--directory research` to `uv`):

### Quick Offline Smoke Verification (`--fast-dev-run --synthetic`)
Runs 1 tiny epoch over synthetic tensors with zero internet downloads:

```powershell
cd research
uv run python -m bloodmnist.train --fast-dev-run --synthetic --output-dir bloodmnist/runs/smoke
uv run python -m bloodmnist.evaluate --run-dir bloodmnist/runs/smoke
```

### Full Training on Local RTX GPU (or CPU Fallback)
Downloads official `bloodmnist_64.npz` into gitignored `data/bloodmnist/`, trains `resnet18` with class-weighted cross-entropy and automatic CUDA AMP (6 GB VRAM friendly), calibrates temperature on `val`, evaluates once on `test`, and exports the verified ONNX artifact + manifest:

```powershell
cd research
uv run python -m bloodmnist.train --arch resnet18 --img-size 64 --epochs 20 --batch-size 128 --lr 1e-3 --seed 42 --output-dir bloodmnist/runs/resnet18_64_s42
uv run python -m bloodmnist.evaluate --run-dir bloodmnist/runs/resnet18_64_s42
uv run python -m bloodmnist.export --run-dir bloodmnist/runs/resnet18_64_s42 --version 0.1.0 --status experimental
```

Supported `--arch` choices: `resnet18` (default), `mobilenet_v3_small`.
Supported `--img-size` choices: `28`, `64` (default), `128`, `224`.

---

## 4. Automated Offline Tests & Static Checks

```powershell
cd research
uv run pytest -v
uv run ruff check bloodmnist
uv run mypy bloodmnist
uv run bandit -r bloodmnist -x bloodmnist/tests -ll
```
