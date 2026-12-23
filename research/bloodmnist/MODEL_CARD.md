# Model Card — BloodMNIST 8-Class Peripheral Blood Cell Classifier (`Experimental`)

> **Research-Only Disclaimer:** This model is an **offline computational hematology benchmark** trained on normal peripheral blood cell crops. It is **not** a medical device, does **not** detect leukemia, lymphoma, or multiple myeloma, and must **never** be used for clinical diagnosis, patient triage, or treatment decisions.

---

## 1. Model Details
- **Model Family (`model_key`):** `vision-bloodmnist-resnet18` (or `vision-bloodmnist-mobilenet-v3-small`)
- **Engine:** `vision`
- **Version:** `0.1.0`
- **Lifecycle Status:** `experimental`
- **Architecture:** PyTorch `resnet18` (compact `3x3` stride-1 stem for `<=64x64`, standard stem for `>=128x128`) or `mobilenet_v3_small`, exported as a single self-contained ONNX graph (`opset 18`) embedding train-split RGB `(mean, std)` buffers and validation-fitted temperature `T`.
- **Input Contract:** Float32 RGB tensor `(B, 3, H, W)` scaled to `[0.0, 1.0]` (`H = W = 64` default).
- **Output Contract:** Float32 temperature-calibrated logits `(B, 8)` across the 8 BloodMNIST cell classes.
- **Manifest Schema:** Validated against [`models/manifest.schema.json`](../../models/manifest.schema.json) with fail-closed SHA-256 verification.

---

## 2. Dataset Provenance & 8 Cell Classes
- **Dataset:** **BloodMNIST** (part of MedMNIST v2; derived from Acevedo et al., *"A dataset of microscopic peripheral blood cell images for development of automatic recognition systems"*, *Data in Brief*, 30:105474, 2020, Hospital Clinic of Barcelona).
- **Canonical Archive Source:** `https://zenodo.org/records/10519652`
- **Upstream License:** Creative Commons Attribution 4.0 International (`CC BY 4.0`). Raw `.npz` files stay local under `data/bloodmnist/` (gitignored) and are never redistributed in this repository.
- **Official Split Counts (17,092 total images, `70% / 10% / 20%`):**
  - `train`: `11,959`
  - `val`: `1,712`
  - `test`: `3,421`
- **Class Taxonomy (`0..7`):**
  0. `basophil`
  1. `eosinophil`
  2. `erythroblast`
  3. `ig` — immature granulocytes (myelocytes, metamyelocytes, promyelocytes)
  4. `lymphocyte`
  5. `monocyte`
  6. `neutrophil`
  7. `platelet`

---

## 3. Split Hygiene, Training & Calibration Protocol
- **Zero Test Leakage:** Normalization statistics (`channel_mean`, `channel_std`) and inverse-frequency class weights are fitted **strictly on `train`**. Checkpoint selection uses **validation macro-F1** only.
- **Post-Hoc Calibration:** Scalar temperature scaling (`T > 0`, L-BFGS on cross-entropy NLL) is fitted **strictly on `val` logits** after training completes. Held-out `test` is evaluated **strictly once**, logging both raw (`T = 1.0`) and calibrated (`T = T*`) **Expected Calibration Error (ECE, 15 bins)**.

---

## 4. Offline Evaluation Metrics (Verified Local RTX 4050 Run)

Recorded from the reproducible run (`seed=42`, `img_size=64`, `epochs=20`, `batch_size=128`, `lr=1e-3`) matching [`models/registry/vision/vision-bloodmnist-resnet18/v0.1.0.manifest.json`](../../models/registry/vision/vision-bloodmnist-resnet18/v0.1.0.manifest.json):

- **Training Git Commit SHA:** `01ff63cb38693f9e326d2378ae23db3155905913`
- **Dataset SHA-256 (`bloodmnist_64.npz`):** `4865e31d7fc4142e6f9a49c52b407b512dbe202e4ab7dd3915f824988e6cb0e6`
- **Exported ONNX SHA-256:** `c1a414bad69f26582aa4ddc5ccb53730570bc065bf970dfd9bedcc286c75a115`
- **Best Validation Macro-F1 (Epoch 17 / 20):** `0.989433`
- **Held-Out Test Accuracy (`n = 3,421`):** `0.985677` (`98.57%`)
- **Held-Out Test Macro-F1 / Weighted-F1:** `0.986275` / `0.985685`
- **Held-Out Test Macro-AUROC (OvR):** `0.999241`
- **Validation-Fitted Temperature (`T*`):** `0.96592`
- **Held-Out Test ECE (15 bins, Raw → Calibrated):** `0.003840` → `0.004515`

| Class Index | Class Key | Official BloodMNIST Label | Precision | Recall | F1 | Test Support |
| --- | --- | --- | --- | --- | --- | --- |
| `0` | `basophil` | `basophil` | `0.9918` | `0.9877` | `0.9897` | `244` |
| `1` | `eosinophil` | `eosinophil` | `0.9968` | `0.9984` | `0.9976` | `624` |
| `2` | `erythroblast` | `erythroblast` | `0.9968` | `0.9871` | `0.9919` | `311` |
| `3` | `ig` | `immature granulocytes (myelocytes, metamyelocytes, promyelocytes)` | `0.9623` | `0.9706` | `0.9665` | `579` |
| `4` | `lymphocyte` | `lymphocyte` | `0.9798` | `0.9959` | `0.9878` | `243` |
| `5` | `monocyte` | `monocyte` | `0.9788` | `0.9754` | `0.9771` | `284` |
| `6` | `neutrophil` | `neutrophil` | `0.9834` | `0.9760` | `0.9797` | `666` |
| `7` | `platelet` | `platelet` | `1.0000` | `1.0000` | `1.0000` | `470` |

---

## 5. Intended Use & Explicit Limitations
- **Intended Use:** Pipeline validation, calibration benchmarking, and SHA-256 model-registry testing on public single-cell peripheral blood microscopy crops.
- **Out-of-Scope / Prohibited Uses:**
  1. **Not Cancer vs. Healthy:** BloodMNIST consists of normal / non-neoplastic peripheral blood cell types gathered from individuals without hematologic malignancy or infection; it **cannot** screen for or rule out leukemia blasts, lymphoma cells, or myeloma plasma cells.
  2. **Single-Institution Stain & Optics Shift:** Images originate from one analyzer/microscope workflow (CellaVision DM96, May-Grünwald-Giemsa stain, Hospital Clinic of Barcelona). External stains, smartphone camera captures, or uncalibrated illuminations are out-of-distribution.
  3. **Single-Cell Crop Gap:** Expects centered single-cell crops, not full-field whole-slide smears with overlapping erythrocytes or artifacts.
