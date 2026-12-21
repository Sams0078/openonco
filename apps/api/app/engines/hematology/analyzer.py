"""Deterministic hematology CBC analyzer (`rule_baseline_v0`).

Compares unit-normalized CBC analytes against draft adult research reference ranges
and emits explicit warnings and limitations. Non-ML baseline; never outputs disease
probabilities or diagnostic claims.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

from dataclasses import dataclass
from typing import Final, Literal

from app.engines.hematology.features import DerivedCbcRatios, compute_derived_ratios
from app.engines.hematology.normalizer import (
    ANALYTE_ORDER,
    AgeBucket,
    AnalyteName,
    NormalizedCbcPanel,
    NormalizedMeasurement,
    RawCbcPanel,
    SexBucket,
    normalize_cbc_panel,
)

RULE_BASELINE_ID: Final[str] = "rule_baseline_v0"
DRAFT_REFERENCE_RANGE_NOTE: Final[str] = (
    "general adult research reference range (draft — not for clinical diagnosis)"
)

RangeFlag = Literal["low", "normal", "high"]

ANALYTE_LABELS: Final[dict[AnalyteName, str]] = {
    "wbc": "WBC",
    "neutrophils": "Neutrophils (ANC)",
    "lymphocytes": "Lymphocytes (ALC)",
    "hemoglobin": "Hemoglobin",
    "platelets": "Platelets",
    "rbc": "RBC",
    "mcv": "MCV",
}


@dataclass(frozen=True)
class ReferenceInterval:
    low: float
    high: float
    note: str = DRAFT_REFERENCE_RANGE_NOTE


# Draft adult research reference intervals in canonical units.
# Sex-stratified draft intervals are used for hemoglobin and RBC when sex_bucket is
# explicitly "male" or "female"; otherwise the combined adult research envelope is used.
def _reference_interval(analyte: AnalyteName, sex_bucket: SexBucket | None) -> ReferenceInterval:
    if analyte == "wbc":
        return ReferenceInterval(4.0, 11.0)
    if analyte == "neutrophils":
        return ReferenceInterval(1.8, 7.5)
    if analyte == "lymphocytes":
        return ReferenceInterval(1.0, 4.0)
    if analyte == "hemoglobin":
        if sex_bucket == "male":
            return ReferenceInterval(13.5, 17.5)
        if sex_bucket == "female":
            return ReferenceInterval(12.0, 16.0)
        return ReferenceInterval(12.0, 17.5)
    if analyte == "platelets":
        return ReferenceInterval(150.0, 400.0)
    if analyte == "rbc":
        if sex_bucket == "male":
            return ReferenceInterval(4.5, 5.9)
        if sex_bucket == "female":
            return ReferenceInterval(4.0, 5.2)
        return ReferenceInterval(4.0, 5.9)
    # mcv
    return ReferenceInterval(80.0, 100.0)


# Extreme-deviation thresholds (canonical units) triggering an additional research review warning.
_EXTREME_THRESHOLDS: Final[dict[AnalyteName, tuple[float | None, float | None]]] = {
    "wbc": (1.0, 50.0),
    "neutrophils": (0.5, 30.0),
    "lymphocytes": (0.3, 25.0),
    "hemoglobin": (7.0, 20.0),
    "platelets": (20.0, 1000.0),
    "rbc": (2.0, 7.5),
    "mcv": (60.0, 125.0),
}

BASE_LIMITATIONS: Final[tuple[str, ...]] = (
    (
        "Deterministic non-ML baseline (rule_baseline_v0); does not compute malignancy "
        "probabilities, ensemble risk scores, or clinical diagnoses."
    ),
    (
        "All thresholds use general adult research reference ranges (draft — not for clinical "
        "diagnosis) and are uncalibrated for pediatric, pregnancy, altitude, or "
        "instrument-specific cohorts."
    ),
    (
        "Single-snapshot CBC evaluation only; cannot separate transient reactive changes "
        "(infection, inflammation, iron/vitamin deficiency) from hematologic neoplasms or "
        "longitudinal trajectories."
    ),
)


@dataclass(frozen=True)
class EvaluatedAnalyte:
    analyte: AnalyteName
    label: str
    value: float
    canonical_unit: str
    input_value: float
    input_unit: str
    unit_converted: bool
    flag: RangeFlag
    reference_low: float
    reference_high: float
    reference_range_note: str


@dataclass(frozen=True)
class CbcAnalysisOutput:
    baseline_id: str
    reference_range_note: str
    age_bucket: AgeBucket | None
    sex_bucket: SexBucket | None
    analytes: tuple[EvaluatedAnalyte, ...]
    derived_ratios: DerivedCbcRatios
    abnormal_count: int
    abnormal_analytes: tuple[AnalyteName, ...]
    unit_conversions_applied: tuple[str, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]


def _flag_value(value: float, interval: ReferenceInterval) -> RangeFlag:
    if value < interval.low:
        return "low"
    if value > interval.high:
        return "high"
    return "normal"


def _evaluate_measurement(
    measurement: NormalizedMeasurement, sex_bucket: SexBucket | None
) -> EvaluatedAnalyte:
    interval = _reference_interval(measurement.analyte, sex_bucket)
    return EvaluatedAnalyte(
        analyte=measurement.analyte,
        label=ANALYTE_LABELS[measurement.analyte],
        value=measurement.value,
        canonical_unit=measurement.canonical_unit,
        input_value=measurement.input_value,
        input_unit=measurement.input_unit,
        unit_converted=measurement.unit_converted,
        flag=_flag_value(measurement.value, interval),
        reference_low=interval.low,
        reference_high=interval.high,
        reference_range_note=interval.note,
    )


def analyze_cbc(raw_panel: RawCbcPanel) -> CbcAnalysisOutput:
    """Validate, normalize, compute derived ratios, and flag a CBC panel."""
    normalized: NormalizedCbcPanel = normalize_cbc_panel(raw_panel)
    panel_map = normalized.as_dict()

    evaluated: list[EvaluatedAnalyte] = []
    abnormal: list[AnalyteName] = []
    conversions: list[str] = []
    extremes: list[str] = []

    for name in ANALYTE_ORDER:
        item = _evaluate_measurement(panel_map[name], normalized.sex_bucket)
        evaluated.append(item)
        if item.flag != "normal":
            abnormal.append(name)
        if item.unit_converted:
            conversions.append(
                f"{name} ({item.input_value:g} {item.input_unit} -> "
                f"{item.value:g} {item.canonical_unit})"
            )
        ext_low, ext_high = _EXTREME_THRESHOLDS[name]
        if (ext_low is not None and item.value <= ext_low) or (
            ext_high is not None and item.value >= ext_high
        ):
            extremes.append(f"{item.label} ({item.value:g} {item.canonical_unit})")

    ratios = compute_derived_ratios(normalized)

    warnings: list[str] = []
    if conversions:
        joined_conv = ", ".join(conversions)
        warnings.append(f"Unit conversion applied to canonical units: {joined_conv}.")
    if ratios.skipped_zero_denominator:
        skipped_str = ", ".join(ratios.skipped_zero_denominator)
        warnings.append(
            f"Derived ratio calculation skipped due to zero denominator: {skipped_str}."
        )
    if normalized.neutrophils.value + normalized.lymphocytes.value > normalized.wbc.value + 0.2:
        warnings.append(
            "Neutrophils + lymphocytes exceed total WBC; "
            "verify differential units and source values."
        )
    if extremes:
        warnings.append(
            "Extreme research deviation outside draft adult intervals observed for: "
            + ", ".join(extremes)
            + "."
        )
    if normalized.sex_bucket in (None, "unknown"):
        warnings.append(
            "sex_bucket not specified (or 'unknown'); unstratified adult draft reference ranges "
            "applied for hemoglobin and RBC."
        )

    return CbcAnalysisOutput(
        baseline_id=RULE_BASELINE_ID,
        reference_range_note=DRAFT_REFERENCE_RANGE_NOTE,
        age_bucket=normalized.age_bucket,
        sex_bucket=normalized.sex_bucket,
        analytes=tuple(evaluated),
        derived_ratios=ratios,
        abnormal_count=len(abnormal),
        abnormal_analytes=tuple(abnormal),
        unit_conversions_applied=tuple(conversions),
        warnings=tuple(warnings),
        limitations=BASE_LIMITATIONS,
    )
