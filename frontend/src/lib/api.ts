import { createClient as createSupabaseClient } from "@/lib/supabase/client";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "";

export type ApiErrorCode = "timeout" | "network" | "http" | "invalid_response";

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status?: number;
  readonly requestId?: string;
  readonly retryable: boolean;

  constructor(message: string, options: { code: ApiErrorCode; status?: number; requestId?: string; retryable?: boolean }) {
    super(message);
    this.name = "ApiError";
    this.code = options.code;
    this.status = options.status;
    this.requestId = options.requestId;
    this.retryable = options.retryable ?? false;
  }
}

function requestId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `req-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

async function accessToken(): Promise<string | null> {
  if (!process.env.NEXT_PUBLIC_SUPABASE_URL || !process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY) return null;
  try {
    const { data, error } = await createSupabaseClient().auth.getSession();
    if (error) throw error;
    return data.session?.access_token ?? null;
  } catch (problem) {
    throw new ApiError(problem instanceof Error ? `Session could not be restored: ${problem.message}` : "Session could not be restored.", {
      code: "network",
      requestId: requestId(),
      retryable: false,
    });
  }
}

function messageFromPayload(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    if (typeof record.message === "string") return record.message;
    if (typeof record.error === "string") return record.error;
  }
  return fallback;
}

async function request<T>(path: string, options: RequestInit = {}, timeoutMs = 12_000, onResponse?: (response: Response) => void): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const safeToRetry = method === "GET" || method === "HEAD";
  const id = requestId();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Request-ID", id);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const token = await accessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const attempts = safeToRetry ? 2 : 1;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    const controller = new AbortController();
    let timedOut = false;
    const timeout = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    const callerSignal = options.signal;
    const relayAbort = () => controller.abort(callerSignal?.reason);
    callerSignal?.addEventListener("abort", relayAbort, { once: true });

    try {
      const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        method,
        headers,
        signal: controller.signal,
        cache: "no-store",
      });
      onResponse?.(response);
      const responseRequestId = response.headers.get("X-Request-ID") ?? id;
      const raw = response.status === 204 ? "" : await response.text();
      let payload: unknown = null;
      if (raw) {
        try {
          payload = JSON.parse(raw);
        } catch {
          throw new ApiError("The server returned an invalid response.", {
            code: "invalid_response",
            status: response.status,
            requestId: responseRequestId,
          });
        }
      }
      if (!response.ok) {
        const retryable = safeToRetry && [502, 503, 504].includes(response.status);
        if (retryable && attempt + 1 < attempts) {
          await new Promise((resolve) => setTimeout(resolve, 250 * (attempt + 1)));
          continue;
        }
        throw new ApiError(messageFromPayload(payload, `Request failed (${response.status}).`), {
          code: "http",
          status: response.status,
          requestId: responseRequestId,
          retryable,
        });
      }
      return payload as T;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      if (timedOut) {
        throw new ApiError("The request timed out. Check service health and try again.", {
          code: "timeout",
          requestId: id,
          retryable: safeToRetry,
        });
      }
      if (callerSignal?.aborted) throw error;
      if (safeToRetry && attempt + 1 < attempts) {
        await new Promise((resolve) => setTimeout(resolve, 250 * (attempt + 1)));
        continue;
      }
      throw new ApiError("The service could not be reached. Check your connection and service status.", {
        code: "network",
        requestId: id,
        retryable: safeToRetry,
      });
    } finally {
      clearTimeout(timeout);
      callerSignal?.removeEventListener("abort", relayAbort);
    }
  }
  throw new ApiError("The service could not be reached.", { code: "network", requestId: id, retryable: safeToRetry });
}

async function requestObject(path: string, options?: RequestInit): Promise<Record<string, any>> {
  const value = await request<unknown>(path, options);
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new ApiError("The server response did not match the expected object shape.", { code: "invalid_response" });
  }
  return value as Record<string, any>;
}

async function requestArray(path: string, options?: RequestInit, onResponse?: (response: Response) => void): Promise<Record<string, any>[]> {
  const value = await request<unknown>(path, options, 12_000, onResponse);
  if (!Array.isArray(value) || value.some((row) => !row || typeof row !== "object" || Array.isArray(row))) {
    throw new ApiError("The server response did not match the expected list shape.", { code: "invalid_response" });
  }
  return value as Record<string, any>[];
}

export interface RoundHistoryQuery {
  limit: number;
  offset: number;
  search?: string;
  source?: string;
  min_multiplier?: number;
  max_multiplier?: number;
  start_at?: string;
  end_at?: string;
  sort?: "newest" | "oldest" | "multiplier_desc" | "multiplier_asc";
}

export const api = {
  roundHistory: async (query: RoundHistoryQuery) => {
    const params = new URLSearchParams();
    Object.entries(query).forEach(([key,value])=>{
      if(value!==undefined && value!=="") params.set(key,String(value));
    });
    let total = 0;
    const items = await requestArray(`/api/rounds?${params.toString()}`, {}, (response)=>{
      const parsed = Number(response.headers.get("X-Total-Count"));
      total = Number.isFinite(parsed) ? parsed : 0;
    });
    return {items,total};
  },
  health: (options?: RequestInit) => requestObject("/api/health", options),
  readiness: (options?: RequestInit) => requestObject("/api/health/ready", options),
  monitor: (options?: RequestInit) => requestObject("/api/health/monitor", options),
  login: (username: string, password: string) => requestObject("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  me: (options?: RequestInit) => requestObject("/api/auth/me", options),
  rounds: (limit = 100, options?: RequestInit) => requestArray(`/api/rounds?limit=${encodeURIComponent(String(limit))}`, options),
  importRounds: (rows: Record<string, unknown>[]) => requestObject("/api/rounds/import", { method: "POST", body: JSON.stringify(rows) }),
  importRoundsFile: async (file: File, source = "historical_import") => {
    const form = new FormData();
    form.append("file", file);
    return requestObject(`/api/rounds/import/file?source=${encodeURIComponent(source)}`, { method: "POST", body: form });
  },
  importSchema: () => requestObject("/api/rounds/import/schema"),
  verifyFairness: (payload: Record<string, unknown>) => requestObject("/api/fairness/verify", { method: "POST", body: JSON.stringify(payload) }),
  fairnessRecords: (options?: RequestInit) => requestArray("/api/fairness/records?limit=100", options),
  checkCommitment: (payload: Record<string, unknown>) => requestObject("/api/fairness/commitments/check", { method: "POST", body: JSON.stringify(payload) }),
  presets: (options?: RequestInit) => requestArray("/api/strategies/presets", options),
  simulate: (payload: Record<string, unknown>) => requestObject("/api/strategies/simulate", { method: "POST", body: JSON.stringify(payload) }),
  sessions: (options?: RequestInit) => requestArray("/api/strategies/sessions?limit=50", options),
  analytics: (options?: RequestInit) => requestObject("/api/analytics/overview", options),
  distribution: (options?: RequestInit) => requestObject("/api/analytics/distribution", options),
  settings: (options?: RequestInit) => requestObject("/api/settings", options),
  updateSettings: (payload: Record<string, unknown>) => requestObject("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
};
