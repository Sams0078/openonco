import type {
  ApiErrorDetail,
  CbcAnalyzeRequest,
  CbcAnalyzeResponse,
  EngineName,
  ErrorResponse,
  HealthResponse,
  HistoryEngineFilter,
  ImagingAnalyzeResponse,
  ModelDetailResponse,
  ModelListResponse,
  RunDeleteResponse,
  RunDetailResponse,
  RunListResponse,
} from "@/types/api";

const BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

const DEFAULT_TIMEOUT_MS = 4000;
const UPLOAD_TIMEOUT_MS = 10000;

export type ApiResult<T> =
  | { ok: true; data: T }
  | {
      ok: false;
      offline: boolean;
      status: number | null;
      message: string;
      details?: ApiErrorDetail[] | null;
    };

async function request<T>(
  path: string,
  init?: RequestInit,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
): Promise<ApiResult<T>> {
  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      cache: "no-store",
      headers: {
        Accept: "application/json",
        ...init?.headers,
      },
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!response.ok) {
      let message = `API returned HTTP ${response.status}`;
      let details: ApiErrorDetail[] | null = null;
      try {
        const body = (await response.json()) as Partial<ErrorResponse>;
        if (body.error?.message) message = body.error.message;
        if (body.error?.details) details = body.error.details;
      } catch {
        // Non-JSON error body: keep the generic message.
      }
      return { ok: false, offline: false, status: response.status, message, details };
    }
    return { ok: true, data: (await response.json()) as T };
  } catch {
    // Network failure, CORS rejection, or timeout. Never substitute fake data.
    return { ok: false, offline: true, status: null, message: "API unreachable" };
  }
}

export function getHealth(): Promise<ApiResult<HealthResponse>> {
  return request<HealthResponse>("/health");
}

export function getModels(engine?: EngineName): Promise<ApiResult<ModelListResponse>> {
  const query = engine ? `?engine=${encodeURIComponent(engine)}` : "";
  return request<ModelListResponse>(`/models${query}`);
}

export function getModel(modelId: string): Promise<ApiResult<ModelDetailResponse>> {
  return request<ModelDetailResponse>(`/models/${encodeURIComponent(modelId)}`);
}

export function analyzeCbc(payload: CbcAnalyzeRequest): Promise<ApiResult<CbcAnalyzeResponse>> {
  return request<CbcAnalyzeResponse>("/cbc/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function analyzeImage(
  file: File,
  subjectRef?: string | null,
  options?: { runBloodMnist?: boolean },
): Promise<ApiResult<ImagingAnalyzeResponse>> {
  const formData = new FormData();
  formData.append("file", file);
  if (subjectRef && subjectRef.trim() !== "") {
    formData.append("subject_ref", subjectRef.trim());
  }
  if (options?.runBloodMnist !== undefined) {
    formData.append("run_bloodmnist", options.runBloodMnist ? "true" : "false");
  }
  return request<ImagingAnalyzeResponse>(
    "/imaging/analyze",
    {
      method: "POST",
      body: formData,
    },
    UPLOAD_TIMEOUT_MS,
  );
}

export function listRuns(params?: {
  engine?: HistoryEngineFilter;
  limit?: number;
  offset?: number;
}): Promise<ApiResult<RunListResponse>> {
  const search = new URLSearchParams();
  if (params?.engine) search.set("engine", params.engine);
  if (params?.limit !== undefined) search.set("limit", String(params.limit));
  if (params?.offset !== undefined) search.set("offset", String(params.offset));
  const qs = search.toString();
  return request<RunListResponse>(`/runs${qs ? `?${qs}` : ""}`);
}

export function getRunDetail(runId: string): Promise<ApiResult<RunDetailResponse>> {
  return request<RunDetailResponse>(`/runs/${encodeURIComponent(runId)}`);
}

export function deleteRun(runId: string): Promise<ApiResult<RunDeleteResponse>> {
  return request<RunDeleteResponse>(`/runs/${encodeURIComponent(runId)}`, {
    method: "DELETE",
  });
}
