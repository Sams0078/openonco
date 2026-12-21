# RFC: V3.0 — Multimodal Fusion and Longitudinal Temporal Modeling

- **Status:** `Future Research` (no code or `multimodal/` / `temporal/` directories on disk in `v0.1.0`)
- **Target Release:** `V3.0`

## Motivation
Single-timepoint CBC panels and single-cell smear crops each provide partial views of hematologic abnormalities. Serial lab trajectories and combined hematology + morphology signals may improve research screening sensitivity while reducing false-positive noise from transient reactive changes.

## Proposed Research Scope
1. **Multimodal Fusion (`CBC + Smear`):**
   - Explore late fusion (calibrated score combination) and intermediate embedding fusion when paired hematology + smear cohorts with verified licenses become available.
   - Define graceful degradation when one modality is missing or fails IQA.
2. **Longitudinal Temporal Filtering:**
   - Evaluate Kalman state-space filtering and trend-slope features across serial CBC visits (using relative day offsets across the anonymization boundary).
   - Enforce strict chronological train/test splits and automated temporal look-ahead checks (see [VALIDATION_AND_LEAKAGE.md](../VALIDATION_AND_LEAKAGE.md)).

## Open Questions & Entry Criteria
- Availability of properly licensed paired multimodal and longitudinal cohorts (e.g., credentialed `MIMIC-IV` under DUA without redistribution, or open institutional datasets).
- Must beat unimodal `V2.0` baselines on matched subject-grouped splits.
