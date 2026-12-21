# Model Card Template

> Copy this template to `docs/models/<engine>-<model-name>-v<semver>.md` when registering a trained model in `M2`/`M3`. Replace all `TBD` fields with real verified values—never fabricate metrics.

---

## 1. Model Details
- **Model ID:** `TBD`
- **Model Key:** `TBD`
- **Engine:** `hematology | vision | multimodal`
- **Version:** `0.1.0`
- **Status:** `experimental | candidate | active | deprecated`
- **Framework:** `TBD (e.g., scikit-learn==1.10.0 or torch==2.11.0+cu128)`
- **Manifest Path:** `models/registry/<engine>/<model-name>/v<semver>.manifest.json`
- **Artifact SHA-256:** `TBD`
- **Git Commit SHA:** `TBD`

## 2. Intended Use
- **Primary Use:** Research-only evaluation of `TBD` under local workstation conditions.
- **Out-of-Scope Uses:** Clinical diagnosis, clinical triage, treatment selection, or autonomous screening of real patients.

## 3. Dataset Provenance
- **Dataset Name:** `TBD`
- **Upstream URL:** `TBD`
- **License & Verification Status:** `TBD (verified: true/false)`
- **Dataset SHA-256:** `TBD`
- **Split Strategy:** `TBD (must specify subject-grouped split ID)`

## 4. Training Configuration
- **Config Path & SHA-256:** `TBD`
- **Random Seed:** `TBD`
- **Preprocessing / Augmentation:** `TBD (train-fold-only fit verified)`
- **Hardware Used:** `TBD`

## 5. Offline Evaluation Metrics
- **Baseline Reference:** `TBD`
- **Evaluation Report Path:** `TBD`
- **Metrics:** `TBD (pending M2/M3 run — list exact split, metric definitions, and confidence intervals if computed)`

## 6. Subgroup & Image Quality (IQA) Failure Modes
- **Demographic / Instrument Shift:** `TBD`
- **IQA / Blur / Stain Sensitivity (Vision):** `TBD`
- **Abstention Triggers:** `TBD`

## 7. Ethical & Clinical Caveats
- Research software only; not cleared or approved as a medical device.
- `TBD (add model-specific limitations matching manifest.limitations[])`
