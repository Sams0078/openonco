"""Unit normalization and physiological range validation for CBC inputs.

Pure domain module: must never import `app.db`, `sqlalchemy`, or `research`.
"""

import math
from dataclasses import dataclass
from typing import Final, Literal

AnalyteName = Literal[
    "wbc",
    "neutrophils",
    "lymphocytes",
    "hemoglobin",
    "platelets",
    "rbc",
    "mcv",
]

AgeBucket = Literal["18-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+"]
SexBucket = Literal["female", "male", "unknown"]

VALID_AGE_BUCKETS: Final[frozenset[str]] = frozenset(
    {"18-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+"}
)
VALID_SEX_BUCKETS: Final[frozenset[str]] = frozenset({"female", "male", "unknown"})

ANALYTE_ORDER: Final[tuple[AnalyteName, ...]] = (
    "wbc",
    "neutrophils",
    "lymphocytes",
    "hemoglobin",
    "platelets",
    "rbc",
    "mcv",
)

CANONICAL_UNITS: Final[dict[AnalyteName, str]] = {
    "wbc": "10^9/L",
    "neutrophils": "10^9/L",
    "lymphocytes": "10^9/L",
    "hemoglobin": "g/dL",
    "platelets": "10^9/L",
    "rbc": "10^12/L",
    "mcv": "fL",
}

# Normalize Unicode micro variants (/uL, /μL -> /µL) while keeping strict unit whitelists.
_UNIT_ALIASES: Final[dict[str, str]] = {
    "g/dL": "g/dL",
    "g/dl": "g/dL",
    "g/L": "g/L",
    "g/l": "g/L",
    "10^9/L": "10^9/L",
    "10^9/l": "10^9/L",
    "/\u00b5L": "/\u00b5L",  # MICRO SIGN µ
    "/\u03bcL": "/\u00b5L",  # GREEK SMALL LETTER MU μ
    "/uL": "/\u00b5L",
    "/ul": "/\u00b5L",
    "10^12/L": "10^12/L",
    "10^12/l": "10^12/L",
    "million/\u00b5L": "million/\u00b5L",
    "million/\u03bcL": "million/\u00b5L",
    "million/uL": "million/\u00b5L",
    "million/ul": "million/\u00b5L",
    "fL": "fL",
    "fl": "fL",
}

# Multiplicative factor to convert a supported unit into that analyte's canonical unit.
# - g/L -> g/dL: divide by 10 (0.1)
# - /µL -> 10^9/L: divide by 1,000 (0.001), since 1 L = 10^6 µL => 10^9/L = 10^3/µL
# - million/µL -> 10^12/L: 1.0 (same numerical scale)
_TO_CANONICAL_FACTOR: Final[dict[AnalyteName, dict[str, float]]] = {
    "hemoglobin": {"g/dL": 1.0, "g/L": 0.1},
    "wbc": {"10^9/L": 1.0, "/\u00b5L": 0.001},
    "neutrophils": {"10^9/L": 1.0, "/\u00b5L": 0.001},
    "lymphocytes": {"10^9/L": 1.0, "/\u00b5L": 0.001},
    "platelets": {"10^9/L": 1.0, "/\u00b5L": 0.001},
    "rbc": {"10^12/L": 1.0, "million/\u00b5L": 1.0},
    "mcv": {"fL": 1.0},
}


@dataclass(frozen=True)
class PhysiologicalBound:
    min_value: float
    max_value: float
    allow_zero: bool


# Bounds in canonical units. Wide enough to admit extreme hematologic pathology (e.g. severe
# cytopenia, zero-count agranulocytosis/lymphopenia/thrombocytopenia, or hyperleukocytosis)
# while rejecting negative or physiologically impossible values.
_BOUNDS: Final[dict[AnalyteName, PhysiologicalBound]] = {
    "wbc": PhysiologicalBound(min_value=0.0, max_value=1000.0, allow_zero=False),
    "neutrophils": PhysiologicalBound(min_value=0.0, max_value=1000.0, allow_zero=True),
    "lymphocytes": PhysiologicalBound(min_value=0.0, max_value=1000.0, allow_zero=True),
    "hemoglobin": PhysiologicalBound(min_value=0.5, max_value=30.0, allow_zero=False),
    "platelets": PhysiologicalBound(min_value=0.0, max_value=5000.0, allow_zero=True),
    "rbc": PhysiologicalBound(min_value=0.2, max_value=15.0, allow_zero=False),
    "mcv": PhysiologicalBound(min_value=25.0, max_value=200.0, allow_zero=False),
}


@dataclass(frozen=True)
class FieldIssue:
    loc: tuple[str, ...]
    code: str
    message: str


class CbcValidationError(ValueError):
    """Raised when one or more CBC fields fail unit or physiological validation."""

    def __init__(self, issues: list[FieldIssue]) -> None:
        summary = "; ".join(f"{'.'.join(i.loc)}: {i.message}" for i in issues)
        super().__init__(summary)
        self.issues = issues


@dataclass(frozen=True)
class AnalyteInput:
    value: float
    unit: str


@dataclass(frozen=True)
class NormalizedMeasurement:
    analyte: AnalyteName
    value: float
    canonical_unit: str
    input_value: float
    input_unit: str
    unit_converted: bool


@dataclass(frozen=True)
class RawCbcPanel:
    wbc: AnalyteInput
    neutrophils: AnalyteInput
    lymphocytes: AnalyteInput
    hemoglobin: AnalyteInput
    platelets: AnalyteInput
    rbc: AnalyteInput
    mcv: AnalyteInput
    age_bucket: str | None = None
    sex_bucket: str | None = None


@dataclass(frozen=True)
class NormalizedCbcPanel:
    wbc: NormalizedMeasurement
    neutrophils: NormalizedMeasurement
    lymphocytes: NormalizedMeasurement
    hemoglobin: NormalizedMeasurement
    platelets: NormalizedMeasurement
    rbc: NormalizedMeasurement
    mcv: NormalizedMeasurement
    age_bucket: AgeBucket | None
    sex_bucket: SexBucket | None

    def as_dict(self) -> dict[AnalyteName, NormalizedMeasurement]:
        return {
            "wbc": self.wbc,
            "neutrophils": self.neutrophils,
            "lymphocytes": self.lymphocytes,
            "hemoglobin": self.hemoglobin,
            "platelets": self.platelets,
            "rbc": self.rbc,
            "mcv": self.mcv,
        }


def canonicalize_unit_token(raw_unit: str) -> str | None:
    return _UNIT_ALIASES.get(raw_unit.strip())


def convert_analyte_value(
    analyte: AnalyteName, value: float, from_unit: str, to_unit: str
) -> float:
    """Deterministically convert `value` between supported units for `analyte`."""
    factors = _TO_CANONICAL_FACTOR[analyte]
    src = canonicalize_unit_token(from_unit)
    dst = canonicalize_unit_token(to_unit)
    if src is None or src not in factors:
        allowed = ", ".join(factors)
        raise ValueError(f"Unsupported unit '{from_unit}' for {analyte} (expected: {allowed}).")
    if dst is None or dst not in factors:
        allowed = ", ".join(factors)
        raise ValueError(
            f"Unsupported target unit '{to_unit}' for {analyte} (expected: {allowed})."
        )
    if not math.isfinite(value):
        raise ValueError(f"Non-finite numeric value for {analyte}.")
    canonical_val = value * factors[src]
    return round(canonical_val / factors[dst], 6)


def _normalize_single(
    analyte: AnalyteName, measurement: AnalyteInput, issues: list[FieldIssue]
) -> NormalizedMeasurement | None:
    factors = _TO_CANONICAL_FACTOR[analyte]
    canonical_unit = CANONICAL_UNITS[analyte]
    unit_token = canonicalize_unit_token(measurement.unit)
    if unit_token is None or unit_token not in factors:
        allowed = ", ".join(factors)
        issues.append(
            FieldIssue(
                loc=(analyte, "unit"),
                code="invalid_unit",
                message=f"Unsupported unit '{measurement.unit}' for {analyte}; allowed: {allowed}.",
            )
        )
        return None

    raw_val = measurement.value
    if isinstance(raw_val, bool) or not math.isfinite(raw_val):
        issues.append(
            FieldIssue(
                loc=(analyte, "value"),
                code="non_finite_value",
                message=f"{analyte} value must be a finite number.",
            )
        )
        return None

    if raw_val < 0:
        issues.append(
            FieldIssue(
                loc=(analyte, "value"),
                code="negative_value",
                message=f"{analyte} cannot be negative.",
            )
        )
        return None

    normalized_val = round(raw_val * factors[unit_token], 6)
    bound = _BOUNDS[analyte]

    if not bound.allow_zero and normalized_val <= 0:
        issues.append(
            FieldIssue(
                loc=(analyte, "value"),
                code="non_positive_value",
                message=f"{analyte} must be greater than zero.",
            )
        )
        return None

    if normalized_val < bound.min_value or normalized_val > bound.max_value:
        issues.append(
            FieldIssue(
                loc=(analyte, "value"),
                code="physiologically_impossible",
                message=(
                    f"{analyte} normalized value ({normalized_val:g} {canonical_unit}) is outside "
                    f"plausible physiological bounds "
                    f"[{bound.min_value:g}, {bound.max_value:g}] {canonical_unit}."
                ),
            )
        )
        return None

    return NormalizedMeasurement(
        analyte=analyte,
        value=normalized_val,
        canonical_unit=canonical_unit,
        input_value=float(raw_val),
        input_unit=unit_token,
        unit_converted=(unit_token != canonical_unit),
    )


def normalize_cbc_panel(panel: RawCbcPanel) -> NormalizedCbcPanel:
    """Validate units and physiological bounds across a CBC panel and convert to canonical units."""
    issues: list[FieldIssue] = []

    raw_map: dict[AnalyteName, AnalyteInput] = {
        "wbc": panel.wbc,
        "neutrophils": panel.neutrophils,
        "lymphocytes": panel.lymphocytes,
        "hemoglobin": panel.hemoglobin,
        "platelets": panel.platelets,
        "rbc": panel.rbc,
        "mcv": panel.mcv,
    }

    normalized_map: dict[AnalyteName, NormalizedMeasurement] = {}
    for analyte in ANALYTE_ORDER:
        result = _normalize_single(analyte, raw_map[analyte], issues)
        if result is not None:
            normalized_map[analyte] = result

    age_bucket: AgeBucket | None = None
    if panel.age_bucket is not None:
        cleaned_age = panel.age_bucket.strip()
        if cleaned_age:
            if cleaned_age not in VALID_AGE_BUCKETS:
                allowed_ages = ", ".join(sorted(VALID_AGE_BUCKETS))
                issues.append(
                    FieldIssue(
                        loc=("age_bucket",),
                        code="invalid_age_bucket",
                        message=(
                            f"Unsupported age_bucket '{panel.age_bucket}'; allowed: {allowed_ages}."
                        ),
                    )
                )
            else:
                age_bucket = cleaned_age  # type: ignore[assignment]

    sex_bucket: SexBucket | None = None
    if panel.sex_bucket is not None:
        cleaned_sex = panel.sex_bucket.strip().lower()
        if cleaned_sex:
            if cleaned_sex not in VALID_SEX_BUCKETS:
                allowed_sex = ", ".join(sorted(VALID_SEX_BUCKETS))
                issues.append(
                    FieldIssue(
                        loc=("sex_bucket",),
                        code="invalid_sex_bucket",
                        message=(
                            f"Unsupported sex_bucket '{panel.sex_bucket}'; allowed: {allowed_sex}."
                        ),
                    )
                )
            else:
                sex_bucket = cleaned_sex  # type: ignore[assignment]

    if issues:
        raise CbcValidationError(issues)

    return NormalizedCbcPanel(
        wbc=normalized_map["wbc"],
        neutrophils=normalized_map["neutrophils"],
        lymphocytes=normalized_map["lymphocytes"],
        hemoglobin=normalized_map["hemoglobin"],
        platelets=normalized_map["platelets"],
        rbc=normalized_map["rbc"],
        mcv=normalized_map["mcv"],
        age_bucket=age_bucket,
        sex_bucket=sex_bucket,
    )
