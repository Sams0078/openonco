# RFC: V2.0 — Advanced Explainability, Uncertainty & Vision Models

- **Status:** `Future Research` (no code or dependencies installed in `v0.1.0`)
- **Target Release:** `V2.0`

## Motivation
`v0.1.0` intentionally uses lean baselines (`scikit-learn` feature importance for hematology and a single-cell baseline classifier for vision) so evaluation pipelines and leakage controls are proven first. `V2.0` explores richer attribution, calibrated uncertainty, and deeper vision architectures.

## Proposed Research Scope
1. **Tabular Explainability & Uncertainty (`hematology`):**
   - Evaluate `shap` for local feature attributions (replacing/supplementing basic `scikit-learn` importance).
   - Evaluate `mapie` for distribution-free conformal prediction sets and abstention bounds.
   - Benchmark `xgboost` / gradient-boosted ensembles against `v0.1.0` linear/tree baselines on subject-grouped splits.
2. **Vision Backbones, Segmentation & Saliency (`vision`):**
   - Benchmark `ResNet` and `EfficientNet` backbones under `torch` (`PyTorch 2.11.0+cu128` or current locked version).
   - Explore `U-Net` cell/nucleus segmentation on licensed smear datasets to move beyond pre-cropped single cells.
   - Benchmark `Grad-CAM` saliency maps with quantitative faithfulness/sanity checks rather than visual cherry-picking.

## Open Questions & Entry Criteria
- `v0.1.0` (`M2`/`M3`) baselines and leakage tests must pass before introducing `V2.0` dependencies.
- Every `V2.0` model must demonstrate measurable improvement over `v0.1.0` baselines on the same subject-grouped test splits.
