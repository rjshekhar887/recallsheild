const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";

export interface Dashboard {
  alerts: number;
  recalls: number;
  pending_tasks: number;
  demo: boolean;
  mock: boolean;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface AuthToken {
  access_token: string;
  token_type: "bearer";
}

export interface User {
  id: string;
  username: string;
  organization_id: string;
  role:
    | "ADMIN"
    | "REGULATORY_OFFICER"
    | "MANUFACTURER"
    | "DISTRIBUTOR"
    | "PHARMACY"
    | "HOSPITAL";
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("recallshield_token");
}

export function saveAccessToken(token: string): void {
  if (typeof window !== "undefined") {
    sessionStorage.setItem("recallshield_token", token);
  }
}

export function clearAccessToken(): void {
  if (typeof window !== "undefined") {
    sessionStorage.removeItem("recallshield_token");
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAccessToken();

  const headers = new Headers(options.headers);

  if (!(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Cannot connect to RecallShield backend. Check whether the API server is running.",
      0
    );
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;

    try {
      const error = await response.json();
      message = error.detail || error.message || message;
    } catch {
      // Keep the default error message.
    }

    if (response.status === 401) {
      clearAccessToken();
    }

    throw new ApiError(message, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export async function login(
  credentials: LoginRequest
): Promise<AuthToken> {
  const result = await apiRequest<AuthToken>("/auth/login", {
    method: "POST",
    body: JSON.stringify(credentials),
  });

  saveAccessToken(result.access_token);
  return result;
}

export function getCurrentUser(): Promise<User> {
  return apiRequest<User>("/auth/me");
}

export function getDashboard(): Promise<Dashboard> {
  return apiRequest<Dashboard>("/dashboard/summary");
}

export function getAlerts<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/alerts${query}`);
}

export function getRecalls<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/recalls${query}`);
}

export function getInventory<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/inventory${query}`);
}

export function getTasks<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/tasks${query}`);
}

export function getNotifications<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/notifications${query}`);
}

export function getAuditLogs<T = unknown>(query = ""): Promise<T> {
  return apiRequest<T>(`/audit-logs${query}`);
}

export function uploadDocument(file: File): Promise<unknown> {
  const form = new FormData();
  form.append("file", file);

  return apiRequest("/documents/upload", {
    method: "POST",
    body: form,
  });
}

export async function createRecall(alert_id: string): Promise<unknown> {
  return apiRequest("/recalls", {
    method: "POST",
    body: JSON.stringify({ alert_id }),
  });
}
