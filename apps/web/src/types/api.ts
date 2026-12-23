export type ApiErrorDetail = { loc: string[]; msg: string; type: string };

export type ApiErrorBody = {
  code: string;
  message: string;
  details: ApiErrorDetail[] | null;
};

/** Every response from the API carries these two fields (API_CONTRACTS.md). */
export interface ApiEnvelope {
  request_id: string;
  research_only: true;
}

export interface ErrorResponse extends ApiEnvelope {
  error: ApiErrorBody;
}

export interface HealthResponse extends ApiEnvelope {
  status: "ok";
  app_name: string;
  database: { status: "ok" };
  registry: { loaded_models: number; invalid_manifests: number };
}

export type EngineName = "hematology" | "vision" | "multimodal";
export type ModelStatus = "experimental" | "candidate" | "active" | "deprecated";

export interface ModelSummary {
  model_id: string;
  model_key: string;
  engine: EngineName;
  version: string;
  status: ModelStatus;
  framework: string;
  artifact_sha256: string;
  intended_use: string;
  created_at: string;
  verified: true;
}

export interface ModelDetail extends ModelSummary {
  dataset_reference: Record<string, unknown>;
  training_configuration: Record<string, unknown>;
  evaluation_metrics: Record<string, unknown>;
  limitations: string[];
  model_card_path: string | null;
  notes: string | null;
}

export interface ModelListResponse extends ApiEnvelope {
  models: ModelSummary[];
}

export interface ModelDetailResponse extends ApiEnvelope {
  model: ModelDetail;
}

// -- M2: Hematology CBC Deterministic Baseline ---------------------------------------------

export type HgbUnit = "g/dL" | "g/L";
export type CellCountUnit = "10^9/L" | "/µL";
export type RbcUnit = "10^12/L" | "million/µL";
export type McvUnit = "fL";

export type AgeBucket = "18-29" | "30-39" | "40-49" | "50-59" | "60-69" | "70-79" | "80+";
export type SexBucket = "female" | "male" | "unknown";
export type RangeFlag = "low" | "normal" | "high";

export type CbcAnalyteName =
  | "wbc"
  | "neutrophils"
  | "lymphocytes"
  | "hemoglobin"
  | "platelets"
  | "rbc"
  | "mcv";

export interface AnalyteMeasurementInput<U extends string = string> {
  value: number;
  unit: U;
}

export interface CbcAnalyzeRequest {
  wbc: AnalyteMeasurementInput<CellCountUnit>;
  neutrophils: AnalyteMeasurementInput<CellCountUnit>;
  lymphocytes: AnalyteMeasurementInput<CellCountUnit>;
  hemoglobin: AnalyteMeasurementInput<HgbUnit>;
  platelets: AnalyteMeasurementInput<CellCountUnit>;
  rbc: AnalyteMeasurementInput<RbcUnit>;
  mcv: AnalyteMeasurementInput<McvUnit>;
  age_bucket?: AgeBucket | null;
  sex_bucket?: SexBucket | null;
  subject_ref?: string | null;
}

export interface CbcAnalyteResult {
  analyte: CbcAnalyteName;
  label: string;
  value: number;
  canonical_unit: string;
  input_value: number;
  input_unit: string;
  unit_converted: boolean;
  flag: RangeFlag;
  reference_low: number;
  reference_high: number;
  reference_range_note: string;
}

export interface CbcDerivedRatios {
  nlr: number | null;
  plr: number | null;
  wbc_to_platelet: number | null;
  skipped_zero_denominator: string[];
}

export interface CbcSummary {
  baseline_id: string;
  abnormal_count: number;
  abnormal_analytes: CbcAnalyteName[];
  unit_conversions_applied: string[];
  age_bucket: AgeBucket | null;
  sex_bucket: SexBucket | null;
  reference_range_note: string;
}

export interface CbcAnalyzeResponse extends ApiEnvelope {
  run_id: string;
  created_at: string;
  disclaimer: string;
  engine: "hematology";
  status: "completed";
  baseline: {
    baseline_id: "rule_baseline_v0";
    kind: "deterministic_rule_baseline";
    reference_range_note: string;
  };
  result: {
    analytes: CbcAnalyteResult[];
    derived_ratios: CbcDerivedRatios;
    summary: CbcSummary;
  };
  warnings: string[];
  limitations: string[];
}

// -- M3: Blood-Smear Vision IQA & Preprocessing Baseline -----------------------------------

export type ImageFormat = "JPEG" | "PNG" | "WEBP" | "BMP";
export type IqaQualityFlag = "pass" | "warning" | "reject";

export interface ImagingMetadata {
  image_sha256: string;
  image_format: ImageFormat;
  source_mode: string;
  byte_length: number;
  exif_stripped: true;
  had_embedded_metadata: boolean;
}

export interface ImagingIqa {
  width_px: number;
  height_px: number;
  aspect_ratio: number;
  channels: number;
  blur_score: number;
  brightness_mean: number;
  contrast_std: number;
  dark_clipped_ratio: number;
  bright_clipped_ratio: number;
  quality_flag: IqaQualityFlag;
  issue_codes: string[];
  issues: string[];
}

export interface ImagingPreprocess {
  target_width_px: number;
  target_height_px: number;
  channels: number;
  color_space: string;
  value_range: number[];
  tensor_shape_chw: number[];
  resized_mean_rgb: number[];
}

export interface ImagingDeviceReadiness {
  selected_device: "cuda" | "cpu";
  cuda_available: boolean;
}

export type ImagingClassificationStatus = "completed" | "abstained" | "model_unavailable";

export interface ImagingClassProbability {
  class_key: string;
  label: string;
  probability: number;
}

export interface ImagingClassificationResult {
  status: ImagingClassificationStatus;
  research_only: true;
  disclaimer: string;
  model_id: string;
  model_key: string;
  model_version: string;
  artifact_sha256: string | null;
  sha256_verified: boolean;
  execution_provider: string | null;
  input_resolution_px: number[];
  temperature: number | null;
  predicted_class: string | null;
  predicted_label: string | null;
  top_probability: number | null;
  probabilities: Record<string, number> | null;
  classes: ImagingClassProbability[];
  unavailable_reason: string | null;
  message: string;
  ood_warning: string;
}

export interface ImagingAnalyzeResponse extends ApiEnvelope {
  run_id: string;
  created_at: string;
  disclaimer: string;
  engine: "vision";
  status: "completed";
  baseline: {
    baseline_id: "iqa_baseline_v0";
    kind: "deterministic_iqa_baseline";
    classification_active: boolean;
  };
  result: {
    metadata: ImagingMetadata;
    iqa: ImagingIqa;
    preprocess: ImagingPreprocess;
    device_ready: ImagingDeviceReadiness;
    classification: ImagingClassificationResult | null;
  };
  warnings: string[];
  limitations: string[];
}

// -- M4: Persisted Analysis Run History ----------------------------------------------------

export type HistoryEngineFilter = "hematology" | "vision";

export interface RunSummaryItem {
  run_id: string;
  engine: EngineName;
  status: string;
  subject_ref: string | null;
  research_only: true;
  created_at: string;
  summary: Record<string, unknown> | null;
}

export interface RunListResponse extends ApiEnvelope {
  disclaimer: string;
  runs: RunSummaryItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface CbcNormalizedEntry {
  value: number;
  canonical_unit: string;
  flag: RangeFlag;
  reference_low: number;
  reference_high: number;
}

export interface CbcInputMetadataEntry {
  input_value: number;
  input_unit: string;
  unit_converted: boolean;
}

export interface CbcRecordDetail {
  age_bucket: string | null;
  sex_bucket: string | null;
  analytes: {
    reference_range_note?: string;
    normalized?: Record<string, CbcNormalizedEntry>;
    input_metadata?: Record<string, CbcInputMetadataEntry>;
  };
  derived: {
    nlr?: number | null;
    plr?: number | null;
    wbc_to_platelet?: number | null;
    skipped_zero_denominator?: string[];
  } | null;
  created_at: string;
}

export interface ImagingRecordDetail {
  image_sha256: string;
  image_format: string;
  width_px: number;
  height_px: number;
  iqa: {
    baseline_id?: string;
    quality_flag?: IqaQualityFlag;
    issue_codes?: string[];
    issues?: string[];
    aspect_ratio?: number;
    channels?: number;
    source_mode?: string;
    byte_length?: number;
    exif_stripped?: boolean;
    had_embedded_metadata?: boolean;
    blur_score?: number;
    brightness_mean?: number;
    contrast_std?: number;
    dark_clipped_ratio?: number;
    bright_clipped_ratio?: number;
    preprocess?: {
      target_width_px?: number;
      target_height_px?: number;
      tensor_shape_chw?: number[];
      resized_mean_rgb?: number[];
    };
    device_ready?: {
      selected_device?: string;
      cuda_available?: boolean;
    };
    classification?: ImagingClassificationResult | null;
  } | null;
  classification?: ImagingClassificationResult | null;
  created_at: string;
}

export interface RunDetailItem extends RunSummaryItem {
  cbc_record: CbcRecordDetail | null;
  imaging_record: ImagingRecordDetail | null;
}

export interface RunDetailResponse extends ApiEnvelope {
  disclaimer: string;
  run: RunDetailItem;
}

export interface RunDeleteResponse extends ApiEnvelope {
  run_id: string;
  deleted: true;
}
