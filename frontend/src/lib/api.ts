import type { TokenResponse } from "../types/api";
import { buildApiUrl, normalizeApiBase } from "./url";

const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);

const ACCESS_KEY = "atlas_access_token";
const REFRESH_KEY = "atlas_refresh_token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, message: string, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY);
}

export function setTokens(tokens: TokenResponse): void {
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

type AuthFailureHandler = () => void;
let onAuthFailure: AuthFailureHandler | null = null;
export function registerAuthFailureHandler(handler: AuthFailureHandler): void {
  onAuthFailure = handler;
}

// Single-flight refresh mutex prevents concurrent 401 responses from triggering
// backend refresh-token reuse detection and revoking the user's session family.
let refreshPromise: Promise<boolean> | null = null;

async function refreshAccessToken(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  const rt = getRefreshToken();
  if (!rt) return false;

  refreshPromise = (async () => {
    try {
      const res = await fetch(buildApiUrl(API_BASE, "/api/v1/auth/refresh"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (!res.ok) {
        clearTokens();
        onAuthFailure?.();
        return false;
      }
      const tokens = (await res.json()) as TokenResponse;
      setTokens(tokens);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const validationMsg =
      Array.isArray(body?.errors) && body.errors.length > 0
        ? body.errors.map((e: { msg?: string }) => e.msg).filter(Boolean).join("; ")
        : "";
    const msg = validationMsg || body?.message || body?.detail || `Request failed (${res.status})`;
    return new ApiError(res.status, String(msg), String(body?.error || "api_error"));
  } catch {
    return new ApiError(res.status, `Request failed (${res.status})`);
  }
}

interface RequestOptions extends RequestInit {
  skipAuth?: boolean;
  _retried?: boolean;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!options.skipAuth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(buildApiUrl(API_BASE, path), { ...options, headers });

  if (res.status === 401 && !options.skipAuth && !options._retried && getRefreshToken()) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiFetch<T>(path, { ...options, _retried: true });
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export async function apiFetchBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res = await fetch(buildApiUrl(API_BASE, path), { headers });
  if (res.status === 401 && getRefreshToken()) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      const retryHeaders = new Headers();
      const nextToken = getAccessToken();
      if (nextToken) retryHeaders.set("Authorization", `Bearer ${nextToken}`);
      res = await fetch(buildApiUrl(API_BASE, path), { headers: retryHeaders });
    }
  }
  if (!res.ok) {
    throw await parseError(res);
  }
  return res.blob();
}

export async function apiDownload(path: string, fallbackName: string): Promise<void> {
  const blob = await apiFetchBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
