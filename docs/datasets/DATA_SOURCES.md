# Candidate Data Sources

> **Status:** `Planned` — No datasets have been downloaded, verified, or trained on yet. All entries below are **pending upstream license verification** before ingestion in `M2`/`M3`.

Raw and processed datasets stay local under `data/` (gitignored) and are never committed to this repository.

---

## Vision (Blood-Smear / Single-Cell Imaging) Candidates

| Candidate | Role in OpenOnco | License Status | Key Caveats & Splitting Rules |
| --- | --- | --- | --- |
| **C-NMC 2019** (ISBI ALL Challenge) | Primary `v0.1.0` (`M3`) binary ALL vs HEM single-cell classification candidate | `Pending upstream license verification` | Contains pre-cropped single cells (not full peripheral blood smears). **Subject-grouped splitting (`GroupKFold`) is mandatory** so cells from the same patient never span train and test folds. |
| **AML-Cytomorphology LMU** | Secondary `v0.1.0`/`V2.0` leukocyte & blast morphology candidate | `Pending upstream license verification` | Single-institution Munich microscopy cohort; domain/stain shift expected against external labs. |
| **BloodMNIST** (MedMNIST) | Pipeline **smoke test only** | `Pending upstream license verification` | Contains low-resolution (`28x28` / resized) **normal peripheral blood cell classes** — **NOT** a cancer-vs-healthy diagnostic benchmark. Never report BloodMNIST accuracy as cancer screening performance. |
| **ALL-IDB** | Optional reference candidate (verify terms first) | `Pending upstream license verification` | Potential **non-commercial / request-gated** license restrictions; do **not** download or train on ALL-IDB until upstream redistribution/usage terms are explicitly confirmed. |

---

## Hematology (CBC Tabular) Candidates

| Candidate | Role in OpenOnco | License Status | Key Caveats & Splitting Rules |
| --- | --- | --- | --- |
| **NHANES** (CDC National Health and Nutrition Examination Survey) | Primary `v0.1.0` (`M2`) reference CBC distribution & unsupervised abnormality baseline | `Pending upstream license verification` (public US government survey data; confirm exact release terms) | Population survey — **explicitly NOT confirmed leukemia, lymphoma, or multiple myeloma ground truth**. Use for reference distributions, derived ratios, and unsupervised/outlier abnormality scoring only. |
| **Audited Peer-Reviewed Clinical CBC Cohorts** | Optional supervised hematology baseline (only if found and verified) | `Pending upstream license verification` | Must have verified open license, explicit lab units, clear diagnostic labeling criteria, and patient/subject IDs for grouped splitting. |
| **MIMIC-IV** | **Deferred (`V2.0`/`V3.0`)** | `Credentialed / DUA / No Redistribution` | Requires PhysioNet credentialing and Data Use Agreement. Never redistribute raw data or trained weights if restricted by DUA terms. |
| **Local Synthetic Fixtures (`scripts/`)** | Unit tests, contract tests, and UI demos (`SYNTHETIC_DEMO`) | Internal synthetic code | Explicitly labeled `SYNTHETIC_DEMO`. **Never** include synthetic fixture results in [docs/models/BENCHMARKS.md](../models/BENCHMARKS.md). |
