# Intended Use and Limitations

> **Status:** `Planned` (governing policy for all `v0.1.0–V5.0` models)

---

## Intended Use

OpenOnco models and analysis pipelines are built strictly for **computational hematology and digital pathology research**, reproducible benchmarking, and educational exploration on local workstations using properly licensed public or synthetic datasets.

---

## Explicit Clinical Non-Goals

OpenOnco is **NOT**:
- A cleared, approved, or certified medical device (FDA, CE, or any other regulatory body).
- Intended for clinical diagnosis, patient triage, ruling in/out leukemia, lymphoma, or multiple myeloma, or guiding therapeutic decisions.
- A replacement for hematopathologist smear review, flow cytometry, cytogenetics, or molecular diagnostics.

---

## Core Scientific & Technical Limitations

1. **Single-Cell Crop vs. Full Peripheral Blood Smear Gap (`M3`):**
   - `v0.1.0` vision baselines trained on datasets such as `C-NMC 2019` operate on **pre-cropped single-cell images**, not whole-slide peripheral blood smears. Real smears contain overlapping cells, staining artifacts, platelets, debris, and variable fields of view.
2. **Population & Laboratory Instrument Shift (`M2`/`M3`):**
   - CBC distributions (e.g., `NHANES`) and microscopy stain profiles vary across analyzer vendors, lab protocols, geographic populations, age groups, and comorbidities. Offline metrics from one cohort do not guarantee generalization elsewhere.
3. **Reference Distribution vs. Confirmed Malignancy Ground Truth (`M2`):**
   - Unsupervised abnormality baselines built on population surveys (`NHANES`) measure statistical deviation from a reference distribution, **not** confirmed hematologic malignancy.
4. **Snapshot vs. Longitudinal Limitation (`v0.1.0`):**
   - `v0.1.0` evaluates single-timepoint CBC snapshots without longitudinal trajectory context (temporal modeling is deferred to `V3.0`).
5. **Abstention Guidance:**
   - When input units are missing/invalid, values are out of physiological bounds, or vision IQA fails (blur, under/over-exposure, low resolution), OpenOnco must **abstain or return explicit warnings/errors** rather than forcing a confident prediction.
