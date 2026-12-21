"""Unit tests for the pure deterministic hematology CBC baseline engine."""

from dataclasses import replace

import pytest

from app.engines.hematology import (
    DRAFT_REFERENCE_RANGE_NOTE,
    RULE_BASELINE_ID,
    AnalyteInput,
    CbcValidationError,
    RawCbcPanel,
    analyze_cbc,
    compute_derived_ratios,
    convert_analyte_value,
    normalize_cbc_panel,
)


def _normal_panel() -> RawCbcPanel:
    return RawCbcPanel(
        wbc=AnalyteInput(6.5, "10^9/L"),
        neutrophils=AnalyteInput(3.9, "10^9/L"),
        lymphocytes=AnalyteInput(2.0, "10^9/L"),
        hemoglobin=AnalyteInput(14.2, "g/dL"),
        platelets=AnalyteInput(240.0, "10^9/L"),
        rbc=AnalyteInput(4.8, "10^12/L"),
        mcv=AnalyteInput(89.0, "fL"),
        age_bucket="40-49",
        sex_bucket="female",
    )


def test_bidirectional_unit_conversions() -> None:
    # Hemoglobin: g/L <-> g/dL
    assert convert_analyte_value("hemoglobin", 142.0, "g/L", "g/dL") == pytest.approx(14.2)
    assert convert_analyte_value("hemoglobin", 14.2, "g/dL", "g/L") == pytest.approx(142.0)

    # Counts: /µL <-> 10^9/L (including ASCII /uL and Greek mu /μL aliases)
    assert convert_analyte_value("wbc", 6500.0, "/µL", "10^9/L") == pytest.approx(6.5)
    assert convert_analyte_value("wbc", 6.5, "10^9/L", "/µL") == pytest.approx(6500.0)
    assert convert_analyte_value("platelets", 250000.0, "/uL", "10^9/L") == pytest.approx(250.0)
    assert convert_analyte_value("lymphocytes", 1800.0, "/\u03bcL", "10^9/L") == pytest.approx(1.8)

    # RBC: million/µL <-> 10^12/L (1:1 numerical scale)
    assert convert_analyte_value("rbc", 4.75, "million/µL", "10^12/L") == pytest.approx(4.75)


def test_panel_normalization_applies_conversions_and_warns() -> None:
    raw = RawCbcPanel(
        wbc=AnalyteInput(7200.0, "/µL"),
        neutrophils=AnalyteInput(4500.0, "/µL"),
        lymphocytes=AnalyteInput(1800.0, "/uL"),
        hemoglobin=AnalyteInput(138.0, "g/L"),
        platelets=AnalyteInput(210000.0, "/µL"),
        rbc=AnalyteInput(4.6, "million/µL"),
        mcv=AnalyteInput(91.0, "fL"),
        age_bucket="30-39",
        sex_bucket="female",
    )
    out = analyze_cbc(raw)
    by_name = {item.analyte: item for item in out.analytes}

    assert by_name["wbc"].value == pytest.approx(7.2)
    assert by_name["wbc"].canonical_unit == "10^9/L"
    assert by_name["wbc"].unit_converted is True
    assert by_name["hemoglobin"].value == pytest.approx(13.8)
    assert by_name["hemoglobin"].canonical_unit == "g/dL"
    assert by_name["hemoglobin"].unit_converted is True
    assert by_name["platelets"].value == pytest.approx(210.0)
    assert by_name["mcv"].unit_converted is False
    assert len(out.unit_conversions_applied) == 6
    assert any("Unit conversion applied" in w for w in out.warnings)


def test_zero_division_guards_for_lymphocytes_and_platelets() -> None:
    zero_lymph = normalize_cbc_panel(
        replace(_normal_panel(), lymphocytes=AnalyteInput(0.0, "10^9/L"))
    )
    ratios_lymph = compute_derived_ratios(zero_lymph)
    assert ratios_lymph.nlr is None
    assert ratios_lymph.plr is None
    assert ratios_lymph.wbc_to_platelet == pytest.approx(6.5 / 240.0, rel=1e-3)
    assert ratios_lymph.skipped_zero_denominator == ("nlr", "plr")

    zero_plt = normalize_cbc_panel(replace(_normal_panel(), platelets=AnalyteInput(0.0, "10^9/L")))
    ratios_plt = compute_derived_ratios(zero_plt)
    assert ratios_plt.nlr == pytest.approx(3.9 / 2.0, rel=1e-3)
    assert ratios_plt.plr == pytest.approx(0.0)
    assert ratios_plt.wbc_to_platelet is None
    assert ratios_plt.skipped_zero_denominator == ("wbc_to_platelet",)

    both_zero_out = analyze_cbc(
        replace(
            _normal_panel(),
            lymphocytes=AnalyteInput(0.0, "10^9/L"),
            platelets=AnalyteInput(0.0, "10^9/L"),
        )
    )
    assert both_zero_out.derived_ratios.nlr is None
    assert both_zero_out.derived_ratios.plr is None
    assert both_zero_out.derived_ratios.wbc_to_platelet is None
    assert any("zero denominator" in w for w in both_zero_out.warnings)


@pytest.mark.parametrize(
    ("override", "expected_field", "expected_code"),
    [
        ({"wbc": AnalyteInput(-1.5, "10^9/L")}, ("wbc", "value"), "negative_value"),
        ({"platelets": AnalyteInput(-10.0, "10^9/L")}, ("platelets", "value"), "negative_value"),
        ({"wbc": AnalyteInput(0.0, "10^9/L")}, ("wbc", "value"), "non_positive_value"),
        (
            {"hemoglobin": AnalyteInput(0.0, "g/dL")},
            ("hemoglobin", "value"),
            "non_positive_value",
        ),
        (
            {"hemoglobin": AnalyteInput(140.0, "g/dL")},
            ("hemoglobin", "value"),
            "physiologically_impossible",
        ),
        (
            {"mcv": AnalyteInput(450.0, "fL")},
            ("mcv", "value"),
            "physiologically_impossible",
        ),
        (
            {"wbc": AnalyteInput(float("nan"), "10^9/L")},
            ("wbc", "value"),
            "non_finite_value",
        ),
        ({"wbc": AnalyteInput(6.5, "mg/dL")}, ("wbc", "unit"), "invalid_unit"),
        ({"age_bucket": "child"}, ("age_bucket",), "invalid_age_bucket"),
        ({"sex_bucket": "invalid"}, ("sex_bucket",), "invalid_sex_bucket"),
    ],
)
def test_negative_and_impossible_values_rejected(
    override: dict[str, object],
    expected_field: tuple[str, ...],
    expected_code: str,
) -> None:
    panel = replace(_normal_panel(), **override)  # type: ignore[arg-type]
    with pytest.raises(CbcValidationError) as exc_info:
        normalize_cbc_panel(panel)
    assert any(
        issue.loc == expected_field and issue.code == expected_code
        for issue in exc_info.value.issues
    )


def test_reference_range_flagging_and_draft_labels() -> None:
    normal_out = analyze_cbc(_normal_panel())
    assert normal_out.baseline_id == RULE_BASELINE_ID
    assert normal_out.abnormal_count == 0
    assert all(a.flag == "normal" for a in normal_out.analytes)
    assert all(a.reference_range_note == DRAFT_REFERENCE_RANGE_NOTE for a in normal_out.analytes)
    assert len(normal_out.limitations) >= 3

    abnormal_panel = RawCbcPanel(
        wbc=AnalyteInput(18.4, "10^9/L"),  # high (> 11.0)
        neutrophils=AnalyteInput(13.2, "10^9/L"),  # high (> 7.5)
        lymphocytes=AnalyteInput(0.7, "10^9/L"),  # low (< 1.0)
        hemoglobin=AnalyteInput(9.6, "g/dL"),  # low (< 13.5 male)
        platelets=AnalyteInput(95.0, "10^9/L"),  # low (< 150.0)
        rbc=AnalyteInput(3.4, "10^12/L"),  # low (< 4.5 male)
        mcv=AnalyteInput(108.0, "fL"),  # high (> 100.0)
        age_bucket="60-69",
        sex_bucket="male",
    )
    abn_out = analyze_cbc(abnormal_panel)
    flags = {item.analyte: item.flag for item in abn_out.analytes}
    assert flags == {
        "wbc": "high",
        "neutrophils": "high",
        "lymphocytes": "low",
        "hemoglobin": "low",
        "platelets": "low",
        "rbc": "low",
        "mcv": "high",
    }
    assert abn_out.abnormal_count == 7

    # Sex-stratified draft adult range check: 12.8 g/dL is normal for female, low for male.
    female_hgb = analyze_cbc(
        replace(_normal_panel(), hemoglobin=AnalyteInput(12.8, "g/dL"), sex_bucket="female")
    )
    male_hgb = analyze_cbc(
        replace(_normal_panel(), hemoglobin=AnalyteInput(12.8, "g/dL"), sex_bucket="male")
    )
    assert {a.analyte: a.flag for a in female_hgb.analytes}["hemoglobin"] == "normal"
    assert {a.analyte: a.flag for a in male_hgb.analytes}["hemoglobin"] == "low"
