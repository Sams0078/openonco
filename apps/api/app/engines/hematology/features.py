"""Derived hematology ratios with deterministic zero-division guards.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

from dataclasses import dataclass

from app.engines.hematology.normalizer import NormalizedCbcPanel


@dataclass(frozen=True)
class DerivedCbcRatios:
    nlr: float | None
    plr: float | None
    wbc_to_platelet: float | None
    skipped_zero_denominator: tuple[str, ...]


def compute_derived_ratios(panel: NormalizedCbcPanel) -> DerivedCbcRatios:
    """Compute NLR, PLR, and WBC-to-Platelet index from canonical CBC values."""
    skipped: list[str] = []

    lymph = panel.lymphocytes.value
    if lymph > 0.0:
        nlr: float | None = round(panel.neutrophils.value / lymph, 4)
        plr: float | None = round(panel.platelets.value / lymph, 4)
    else:
        nlr = None
        plr = None
        skipped.extend(["nlr", "plr"])

    plt = panel.platelets.value
    if plt > 0.0:
        wbc_to_platelet: float | None = round(panel.wbc.value / plt, 4)
    else:
        wbc_to_platelet = None
        skipped.append("wbc_to_platelet")

    return DerivedCbcRatios(
        nlr=nlr,
        plr=plr,
        wbc_to_platelet=wbc_to_platelet,
        skipped_zero_denominator=tuple(skipped),
    )
