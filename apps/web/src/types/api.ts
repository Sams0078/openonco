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
