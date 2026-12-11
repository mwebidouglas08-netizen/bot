
// Use same-origin API routes by default; Next.js rewrites /api/* to BACKEND_API_URL
// when a persistent FastAPI service is configured. Never call a user's localhost from production.
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("token");
}
export function setToken(token: string) { localStorage.setItem("token", token); }
export function clearToken() { localStorage.removeItem("token"); }

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = { "Content-Type": "application/json", ...(options.headers as any || {}) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { const j = await res.json(); msg = j.detail || JSON.stringify(j); } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => request<any>("/api/health"),
  monitor: () => request<any>("/api/health/monitor"),
  login: (username: string, password: string) => request<any>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  me: () => request<any>("/api/auth/me"),
  rounds: (limit=100) => request<any[]>(`/api/rounds?limit=${limit}`),
  importRounds: (rows: any[]) => request<any>("/api/rounds/import", { method: "POST", body: JSON.stringify(rows) }),
  verifyFairness: (payload: any) => request<any>("/api/fairness/verify", { method: "POST", body: JSON.stringify(payload) }),
  fairnessRecords: () => request<any[]>("/api/fairness/records?limit=100"),
  checkCommitment: (payload: any) => request<any>("/api/fairness/commitments/check", { method: "POST", body: JSON.stringify(payload) }),
  presets: () => request<any[]>("/api/strategies/presets"),
  simulate: (payload: any) => request<any>("/api/strategies/simulate", { method: "POST", body: JSON.stringify(payload) }),
  sessions: () => request<any[]>("/api/strategies/sessions?limit=50"),
  analytics: () => request<any>("/api/analytics/overview"),
  distribution: () => request<any>("/api/analytics/distribution"),
  settings: () => request<any>("/api/settings"),
  updateSettings: (payload: any) => request<any>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
};
