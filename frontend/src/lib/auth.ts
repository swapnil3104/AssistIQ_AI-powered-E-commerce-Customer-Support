import { get, post, setAuthTokenProvider, LoginCredentials, LoginResponse, User } from "./api";

// Store token in memory (prefer HttpOnly Secure cookies in production)
let storedToken: string | null = null;
let storedUser: User | null = null;

setAuthTokenProvider(() => (isTokenExpired(storedToken) ? null : storedToken));

interface JwtPayload {
  sub?: string;
  email?: string;
  role?: "customer" | "agent" | "admin";
  exp?: number;
}

function decodeJwtPayload(token: string): JwtPayload | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    return JSON.parse(atob(padded)) as JwtPayload;
  } catch {
    return null;
  }
}

function isTokenExpired(token: string | null): boolean {
  if (!token) return true;
  const payload = decodeJwtPayload(token);
  if (!payload) return true;
  if (typeof payload.exp === "number") {
    return payload.exp * 1000 <= Date.now();
  }
  return false;
}

export interface RegisterPayload {
  username: string;
  email: string;
  password: string;
}

export interface MessageResponse {
  message: string;
}

/** Register a new customer account. */
export async function register(payload: RegisterPayload): Promise<MessageResponse> {
  return post<MessageResponse>("/auth/register", payload);
}

/** Request a password reset link for the provided email address. */
export async function requestPasswordReset(email: string): Promise<MessageResponse> {
  return post<MessageResponse>("/auth/forgot-password", { email });
}

/** Perform login and store the token. */
export async function login(credentials: LoginCredentials): Promise<LoginResponse> {
  const response = await post<LoginResponse>("/auth/login", credentials);
  const payload = decodeJwtPayload(response.access_token);
  if (!payload || !payload.sub) {
    throw new Error("Received invalid authentication token");
  }
  storedToken = response.access_token;
  storedUser = {
    id: payload.sub,
    email: payload.email || "",
    role: payload.role || "customer",
  };
  return response;
}

/** Clear the stored token and user. */
export async function logout(): Promise<void> {
  try {
    if (storedToken) {
      await post<void>("/auth/logout");
    }
  } catch {
    // Ignore logout errors while ensuring client state is cleared
  } finally {
    storedToken = null;
    storedUser = null;
  }
}

/** Get the current authenticated user. */
export async function getCurrentUser(): Promise<User | null> {
  if (isTokenExpired(storedToken)) {
    storedToken = null;
    storedUser = null;
    return null;
  }
  if (storedUser) {
    return storedUser;
  }
  try {
    const user: User = await get<User>("/auth/me");
    storedUser = user;
    return user;
  } catch {
    storedToken = null;
    storedUser = null;
    return null;
  }
}

/** Check if the current user has a specific role. */
export function hasRole(role: "customer" | "agent" | "admin"): boolean {
  return isAuthenticated() && storedUser?.role === role;
}

/** Check if the current user is authenticated. */
export function isAuthenticated(): boolean {
  return !isTokenExpired(storedToken) && storedUser !== null && !!storedUser.id;
}