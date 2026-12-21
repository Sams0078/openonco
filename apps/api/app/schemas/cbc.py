"""Pydantic v2 request and response schemas for CBC hematology baseline analysis."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.engines.hematology.analyzer import DRAFT_REFERENCE_RANGE_NOTE, RULE_BASELINE_ID
from app.engines.hematology.normalizer import AgeBucket, AnalyteName, SexBucket
from app.inference.base import DISCLAIMER

RangeFlag = Literal["low", "normal", "high"]


class AnalyteMeasurementInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    value: float = Field(..., allow_inf_nan=False)
    unit: str = Field(..., min_length=1, max_length=24)


class CbcAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wbc: AnalyteMeasurementInput
    neutrophils: AnalyteMeasurementInput
    lymphocytes: AnalyteMeasurementInput
    hemoglobin: AnalyteMeasurementInput
    platelets: AnalyteMeasurementInput
    rbc: AnalyteMeasurementInput
    mcv: AnalyteMeasurementInput
    age_bucket: str | None = Field(default=None, max_length=16)
    sex_bucket: str | None = Field(default=None, max_length=16)
    subject_ref: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9._-]+$",
        description=(
            "Optional opaque non-identifying subject reference (no spaces, names, or emails)."
        ),
    )

    @field_validator("age_bucket", "sex_bucket", mode="before")
    @classmethod
    def _empty_string_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CbcAnalyteResultSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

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


class CbcDerivedRatiosSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    nlr: float | None
    plr: float | None
    wbc_to_platelet: float | None
    skipped_zero_denominator: list[str]


class CbcSummarySchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    baseline_id: str = RULE_BASELINE_ID
    abnormal_count: int
    abnormal_analytes: list[AnalyteName]
    unit_conversions_applied: list[str]
    age_bucket: AgeBucket | None
    sex_bucket: SexBucket | None
    reference_range_note: str = DRAFT_REFERENCE_RANGE_NOTE


class CbcResultPayloadSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    analytes: list[CbcAnalyteResultSchema]
    derived_ratios: CbcDerivedRatiosSchema
    summary: CbcSummarySchema


class CbcBaselineInfoSchema(BaseModel):
    model_config = ConfigDict(frozen=True)

    baseline_id: Literal["rule_baseline_v0"] = "rule_baseline_v0"
    kind: Literal["deterministic_rule_baseline"] = "deterministic_rule_baseline"
    reference_range_note: str = DRAFT_REFERENCE_RANGE_NOTE


class CbcAnalyzeResponse(BaseModel):
    """M2 CBC response matching OpenOnco's PredictionEnvelope contract."""

    model_config = ConfigDict(frozen=True)

    request_id: str
    run_id: str
    created_at: str
    research_only: Literal[True] = True
    disclaimer: str = DISCLAIMER
    engine: Literal["hematology"] = "hematology"
    status: Literal["completed"] = "completed"
    baseline: CbcBaselineInfoSchema = Field(default_factory=CbcBaselineInfoSchema)
    result: CbcResultPayloadSchema
    warnings: list[str]
    limitations: list[str]
