let configuredBaseURL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
let authTokenProvider: (() => string | null) | null = null;

/** Base URL for the API – update via initApi() before making requests */
export const baseURL = configuredBaseURL;

export interface LoginCredentials {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
}

export interface User {
  id: string;
  email: string;
  role: "customer" | "agent" | "admin";
}

/** Register a callback that returns the current access token (if any). */
export function setAuthTokenProvider(provider: () => string | null): void {
  authTokenProvider = provider;
}

/** Initialize the API base URL (typically from Vite env vars) */
export function initApi(url: string) {
  configuredBaseURL = url.replace(/\/+$/, "");
}

/** Perform a fetch call with JSON body and JSON response */
async function fetchJson<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const normalizedEndpoint = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
  const url = `${configuredBaseURL}${normalizedEndpoint}`;
  const headers = new Headers(options.headers);
  if (options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = authTokenProvider ? authTokenProvider() : null;
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}));
    throw new Error(
      errBody.detail || `Request failed: ${response.status} ${response.statusText}`
    );
  }

  return response.json();
}

/** API call: GET */
export function get<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  return fetchJson<T>(endpoint, { method: "GET", ...options });
}

/** API call: POST */
export function post<T>(endpoint: string, body?: unknown, options: RequestInit = {}): Promise<T> {
  return fetchJson<T>(endpoint, {
    method: "POST",
    body: body !== undefined ? JSON.stringify(body) : undefined,
    ...options,
  });
}

/** API call: PUT */
export function put<T>(endpoint: string, body: unknown, options: RequestInit = {}): Promise<T> {
  return fetchJson<T>(endpoint, {
    method: "PUT",
    body: JSON.stringify(body),
    ...options,
  });
}

/** API call: PATCH */
export function patch<T>(endpoint: string, body: unknown, options: RequestInit = {}): Promise<T> {
  return fetchJson<T>(endpoint, {
    method: "PATCH",
    body: JSON.stringify(body),
    ...options,
  });
}

/** API call: DELETE */
export function remove<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  return fetchJson<T>(endpoint, { method: "DELETE", ...options });
}