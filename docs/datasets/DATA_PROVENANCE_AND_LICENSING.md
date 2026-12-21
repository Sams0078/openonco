# Data Provenance and Licensing

> **Status:** `Planned` (`M2–M3` enforcement)

Every dataset used in `research/` must pass provenance and license verification **before** download, preprocessing, or training.

---

## Mandatory Pre-Ingestion Checklist

Before adding or using any dataset locally under `data/`:

1. **Upstream Source Identified:** Record canonical institutional/publication URL and DOI/PMID if applicable.
2. **License Verified:** Confirm license text directly from the upstream source (never rely on third-party mirrors or undocumented Kaggle re-uploads).
3. **Redistribution & Model-Weight Terms Checked:** Verify whether non-commercial restrictions or DUAs limit sharing derived artifacts or manifests.
4. **No PHI / Direct Identifiers:** Confirm upstream dataset is formally de-identified and contains no unstripped patient names, MRNs, or EXIF/DICOM identifiers.
5. **Units & Label Definitions Documented:** Confirm explicit units for every CBC column or exact class definitions for microscopy labels.
6. **Subject Grouping Key Confirmed:** Identify the patient/subject ID column required for `GroupKFold` splitting (see [VALIDATION_AND_LEAKAGE.md](../VALIDATION_AND_LEAKAGE.md)).
7. **Checksum Recorded:** Compute SHA-256 of the downloaded archive / split manifest and log it in `models/registry/*.manifest.json`.

---

## Attribution & Verification Tracking Table

| Dataset | Upstream Source | License | Attribution Required | Status |
| --- | --- | --- | --- | --- |
| `C-NMC 2019` | `TBD (verify canonical TCIA/ISBI URL)` | `Pending Verification` | `Pending Verification` | `Pending Verification` |
| `AML-Cytomorphology LMU` | `TBD (verify canonical TCIA/LMU URL)` | `Pending Verification` | `Pending Verification` | `Pending Verification` |
| `BloodMNIST` | `TBD (verify MedMNIST URL)` | `Pending Verification` | `Pending Verification` | `Pending Verification` |
| `ALL-IDB` | `TBD (verify Università degli Studi di Milano URL)` | `Pending Verification` | `Pending Verification` | `Pending Verification` |
| `NHANES` | `TBD (verify CDC/NCHS release URL)` | `Pending Verification` | `Pending Verification` | `Pending Verification` |

---

## Strict Prohibitions

- **Never** commit raw or processed datasets (`*.csv`, `*.parquet`, images, archives) to Git.
- **Never** ingest undocumented Kaggle dumps with missing provenance or unclear licensing.
- **Never** train on datasets with `license_verified: false` for any `candidate` or `active` manifest.
