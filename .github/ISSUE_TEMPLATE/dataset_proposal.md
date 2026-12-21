---
name: Dataset Proposal
about: Propose a public, properly licensed dataset for offline research in OpenOnco
title: "[Dataset]: "
labels: ["dataset"]
assignees: ""
---

## Dataset Overview
- **Dataset Name:**
- **Target Engine:** (`hematology` | `vision` | `multimodal`)
- **Canonical Upstream URL / DOI:**

## Licensing & Provenance (Required)
- **Upstream License:** (exact license name and link to license text)
- **Redistribution / Model-Weight Restrictions:** (commercial/non-commercial, DUA, citation requirements)
- **De-identification Confirmed:** [ ] Yes — upstream dataset contains no direct patient identifiers or unstripped EXIF/DICOM PHI.

## Technical & Validation Details
- **Explicit Units / Class Definitions:** (list exact lab units for CBC analytes or class taxonomy for microscopy images)
- **Patient / Subject Grouping Key:** (column or metadata field used for `GroupKFold` splitting)
- **Known Biases & Limitations:** (single-center, instrument/stain shift, demographic skew, single-cell crop vs full smear)
- **Proposed Role:** (`primary baseline` | `secondary benchmark` | `smoke test only` | `deferred`)
