# Validation and Leakage Prevention

> **Status:** `Planned` (`M2–M3` implementation in `research/validation/` and `apps/api/tests/leakage/`)

Medical ML benchmarks are easily invalidated by patient overlap, near-duplicate microscopy crops, or preprocessing leakage. OpenOnco enforces the following rules for all offline experiments.

---

## 1. Mandatory Subject-Grouped Splitting (`GroupKFold`)
- **Rule:** All train/validation/test splits must group by patient/subject identifier (`GroupKFold` or `StratifiedGroupKFold`).
- **Why:** In single-cell datasets (such as `C-NMC 2019`) or multi-visit CBC cohorts, random cell-level or row-level splitting allows samples from the same patient into both train and test folds, inflating metrics via patient/stain memorization.
- **Verification:** Automated check asserts zero intersection of subject IDs across train, validation, and test splits.

## 2. Perceptual-Hash Duplicate Detection (`imagehash`)
- **Rule:** Before splitting microscopy datasets in `M3`, compute perceptual hashes (`phash` / `dhash` via `imagehash`, already installed in the `research` extra) across all images.
- **Action:** Exact or near-duplicate images within a configurable Hamming distance threshold must be clustered into the same group before `GroupKFold` splitting (or deduplicated with an explicit audit log).

## 3. Train-Fold-Only Fitting
- **Rule:** Every stateful transformer—scalers, imputers, feature selectors, class-imbalance resamplers, and threshold calibrators—must be fit **strictly inside each training fold** (`sklearn.pipeline.Pipeline` or explicit fold-local fit).
- **Prohibited:** Fitting scalers, imputers, or normalization statistics on the full dataset prior to splitting.

## 4. Temporal Look-Ahead Checks (`V3.0` / Longitudinal Data)
- For any multi-visit or longitudinal CBC data, splits and feature engineering must enforce strict chronological ordering so future lab measurements or diagnoses never leak into earlier timepoints.

## 5. Automated Import-Boundary Assertions
- `apps/api/tests/security/` and `apps/api/tests/leakage/` will verify via static AST/import inspection that:
  - `apps/api/app/` contains **zero imports** from `research/`.
  - `apps/api/app/engines/` contains **zero imports** from `apps/api/app/db/` ORM models.
