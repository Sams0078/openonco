# ADR-005: Deferring Advanced ML, Explainability, and RAG Beyond `v0.1.0`

- **Status:** Accepted (`Implemented` in `apps/api/pyproject.toml` dependency scope)
- **Date:** 2026-12-21

## Context
Installing complex explainability, conformal prediction, ensemble, segmentation, temporal filtering, and LLM/RAG libraries in `v0.1.0` bloats dependencies, slows iteration, and risks shipping unvalidated complexity before clean baselines and leakage-free evaluation pipelines exist.

## Decision
Defer the following libraries and capabilities out of `v0.1.0`:
- **`V2.0` (`Future Research`):** `shap`, `mapie` conformal bounds, `xgboost` ensembles, `ResNet`/`EfficientNet` benchmarking, `U-Net` segmentation, `Grad-CAM` saliency evaluation. (`v0.1.0` hematology uses basic `scikit-learn` feature importance only.)
- **`V3.0` (`Future Research`):** Multimodal CBC + vision fusion and longitudinal Kalman trend filtering.
- **`V4.0` (`Future Research`):** Literature RAG (`langchain` or custom pipelines, `pgvector` indexing, citation verification).

Do not install these packages in `apps/api/pyproject.toml` or create empty directories for them on disk until their respective milestones open.

## Consequences
- **Positive:** Fast, lean `v0.1.0` prototype with clear baselines and lower dependency/CVE surface area.
- **Negative / Trade-offs:** Advanced uncertainty bounds and rich visual/SHAP explanations are not available in `v0.1.0` and must be clearly documented as deferred in `README.md` and `ROADMAP.md`.
