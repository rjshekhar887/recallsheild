const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export interface Dashboard {
  alerts: number;
  recalls: number;
  pending_tasks: number;
  demo: boolean;
  mock: boolean;
}
export interface LoginRequest { username: string; password: string }
export interface AuthToken { access_token: string; token_type: "bearer" }
export type Role = "ADMIN" | "REGULATORY_OFFICER" | "MANUFACTURER" | "DISTRIBUTOR" | "PHARMACY" | "HOSPITAL";
export interface User { id: string; username: string; organization_id: string; role: Role }
export interface Page<T> { items: T[]; total: number; page: number; size: number }
export interface Evidence { source_url: string; mode: string; published: string | null; excerpt: string; sha256: string; reference: string }
export interface Alert { id: string; classification: "QUALITY_ALERT" | "RECALL_INSTRUCTION"; product_name: string; batch_number: string; evidence: Evidence; batch_id: string | null; verified: boolean }
export interface Resolution { batch_id: string | null; confidence: number; reference: string; ambiguous: boolean }
export interface Recall { id: string; alert_id: string; batch_id: string; state: "DRAFT" | "UNDER_REVIEW" | "ACTIVE" | "IN_PROGRESS" | "AWAITING_VERIFICATION" | "CLOSED" }
export interface Decision { reason: string; reference: string }
export interface Job { id: string; kind: string; target_id: string; state: "PENDING" | "RUNNING" | "FAILED" | "DONE"; attempts: number; error: string | null }
export interface TraceLocation { organization_id: string; quantity: number; potential: boolean; reference: string }
export interface Trace { batch_id: string; unit: string; locations: TraceLocation[]; unknown: number | null }
export interface Graph { nodes: { id: string; name: string }[]; edges: { id: string; sender_id: string; recipient_id: string | null; batch_id: string; quantity: number; unit: string; reference: string }[] }
export interface Reconciliation { unit: string; total: number | null; confirmed: number; potential: number; accounted: number; verified_withdrawal: number; unaccounted: number | null; reconciliation_pct: number | null; withdrawal_pct: number | null; response_pct: number | null; evidence_pct: number | null; pending: number; overdue: number; dispositions: { disposition: string; quantity: number; verified: boolean }[] }
export interface Task { id: string; recall_id: string; organization_id: string; state: string; quantity: number; potential: boolean; due_at: string; priority: string; kind: string }
export interface ExtractedField { name: string; original: string; normalized: string | null; confidence: number; reference: string }
export interface DocumentRecord { document_id: string; fields: ExtractedField[] }
export interface UploadedDocument { id: string; organization_id: string; sha256: string; media_type: string; status: "UPLOADED" | "PROCESSING" | "REVIEW_REQUIRED" | "COMPLETED" | "FAILED"; records: DocumentRecord[] }
export interface ReviewCase { id: string; target_id: string; kind: string; resolved: boolean }
export interface Movement { reason: string; reference: string; key: string; source: string; destination: string; quantity: number; unit: string; document_id: string }

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string, public correlationId?: string) {
    super(message); this.name = "ApiError";
  }
}
export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("recallshield_token");
}
export function saveAccessToken(token: string): void {
  if (typeof window !== "undefined") sessionStorage.setItem("recallshield_token", token);
}
export function clearAccessToken(): void {
  if (typeof window !== "undefined") sessionStorage.removeItem("recallshield_token");
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAccessToken();
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers, cache: "no-store" });
  } catch {
    throw new ApiError("Cannot connect to RecallShield backend. Check whether the API server is running.", 0);
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code: string | undefined;
    let correlationId: string | undefined;
    try {
      const error = await response.json();
      message = error.message || error.detail || message;
      code = error.code;
      correlationId = error.correlation_id;
    } catch { /* Keep the HTTP fallback. */ }
    if (response.status === 401) clearAccessToken();
    throw new ApiError(message, response.status, code, correlationId);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
function query(page = 1, size = 25): string { return `?page=${page}&size=${size}`; }
export async function login(credentials: LoginRequest): Promise<AuthToken> {
  const result = await apiRequest<AuthToken>("/auth/login", { method: "POST", body: JSON.stringify(credentials) });
  saveAccessToken(result.access_token); return result;
}
export const getCurrentUser = () => apiRequest<User>("/auth/me");
export const getDashboard = () => apiRequest<Dashboard>("/dashboard/summary");
export const getAlerts = (page = 1, size = 25) => apiRequest<Page<Alert>>(`/alerts${query(page, size)}`);
export const getAlert = (id: string) => apiRequest<Alert>(`/alerts/${encodeURIComponent(id)}`);
export const getAlertResolution = (id: string) => apiRequest<Resolution>(`/alerts/${encodeURIComponent(id)}/resolution`);
export const reviewAlert = (id: string, body: Decision & { batch_id: string }) => apiRequest<Alert>(`/alerts/${encodeURIComponent(id)}/review`, { method: "POST", body: JSON.stringify(body) });
export const getRecalls = (page = 1, size = 25) => apiRequest<Page<Recall>>(`/recalls${query(page, size)}`);
export const getRecall = (id: string) => apiRequest<Recall>(`/recalls/${encodeURIComponent(id)}`);
export const createRecall = (alert_id: string) => apiRequest<Recall>("/recalls", { method: "POST", body: JSON.stringify({ alert_id }) });
export const recallDecision = (id: string, action: "review" | "activate" | "submit" | "close" | "reopen" | "exception", body: Decision) => apiRequest<Recall>(`/recalls/${encodeURIComponent(id)}/${action}`, { method: "POST", body: JSON.stringify(body) });
export const startTrace = (id: string, body: Decision) => apiRequest<Job>(`/recalls/${encodeURIComponent(id)}/trace`, { method: "POST", body: JSON.stringify(body) });
export const getTrace = (id: string) => apiRequest<Trace>(`/recalls/${encodeURIComponent(id)}/trace`);
export const getRecallGraph = (id: string) => apiRequest<Graph>(`/recalls/${encodeURIComponent(id)}/graph`);
export const getReconciliation = (id: string) => apiRequest<Reconciliation>(`/recalls/${encodeURIComponent(id)}/reconciliation`);
export const getRecallTasks = (id: string, page = 1, size = 25) => apiRequest<Page<Task>>(`/recalls/${encodeURIComponent(id)}/tasks${query(page, size)}`);
export const getJob = (id: string) => apiRequest<Job>(`/jobs/${encodeURIComponent(id)}`);
export const retryJob = (id: string, body: Decision) => apiRequest<Job>(`/jobs/${encodeURIComponent(id)}/retry`, { method: "POST", body: JSON.stringify(body) });
export const getTasks = (page = 1, size = 25) => apiRequest<Page<Task>>(`/tasks${query(page, size)}`);
export const getInventory = (page = 1, size = 25) => apiRequest(`/inventory${query(page, size)}`);
export const getNotifications = (page = 1, size = 25) => apiRequest(`/notifications${query(page, size)}`);
export const getAuditLogs = (page = 1, size = 25) => apiRequest(`/audit-logs${query(page, size)}`);
export const getReviews = (page = 1, size = 25) => apiRequest<Page<ReviewCase>>(`/reviews${query(page, size)}`);
export const uploadDocument = (file: File) => {
  const form = new FormData(); form.append("file", file);
  return apiRequest<UploadedDocument>("/documents/upload", { method: "POST", body: form });
};
export const getDocument = (id: string) => apiRequest<UploadedDocument>(`/documents/${encodeURIComponent(id)}`);
export const reviewDocument = (id: string, body: Decision) => apiRequest<UploadedDocument>(`/documents/${encodeURIComponent(id)}/review`, { method: "POST", body: JSON.stringify(body) });
export const getDocumentContent = (id: string) => apiRequest(`/documents/${encodeURIComponent(id)}/content`);
export const taskDecision = (id: string, action: "acknowledge" | "confirm" | "verify" | "reject" | "escalate", body: Decision) => apiRequest<Task>(`/tasks/${encodeURIComponent(id)}/${action}`, { method: "POST", body: JSON.stringify(body) });
export const submitTaskEvidence = (id: string, body: Movement) => apiRequest<Task>(`/tasks/${encodeURIComponent(id)}/evidence`, { method: "POST", body: JSON.stringify(body) });
export const getTaskHistory = (id: string) => apiRequest(`/tasks/${encodeURIComponent(id)}/history`);
export const runDemoSimulation = (seed: number) => apiRequest("/demo/run", { method: "POST", body: JSON.stringify({ seed }) });
