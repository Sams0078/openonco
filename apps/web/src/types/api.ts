export type ApiErrorBody = {
  code: string;
  message: string;
  details: { loc: string[]; msg: string; type: string }[] | null;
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
