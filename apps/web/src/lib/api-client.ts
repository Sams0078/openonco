import type {
  EngineName,
  ErrorResponse,
  HealthResponse,
  ModelDetailResponse,
  ModelListResponse,
} from "@/types/api";

const BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

const TIMEOUT_MS = 4000;

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; offline: boolean; status: number | null; message: string };

async function request<T>(path: string): Promise<ApiResult<T>> {
  try {
    const response = await fetch(`${BASE_URL}${path}`, {
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!response.ok) {
      let message = `API returned HTTP ${response.status}`;
      try {
        const body = (await response.json()) as Partial<ErrorResponse>;
        if (body.error?.message) message = body.error.message;
      } catch {
        // Non-JSON error body: keep the generic message.
      }
      return { ok: false, offline: false, status: response.status, message };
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
