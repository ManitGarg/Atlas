export const DEFAULT_API_BASE = "http://127.0.0.1:8000";

/**
 * Normalize VITE_API_BASE_URL to the backend origin only.
 * Strips trailing slashes and any accidental trailing /api/v1 suffix
 * so endpoints containing /api/v1 never produce /api/v1/api/v1/...
 */
export function normalizeApiBase(raw?: string): string {
  const trimmed = (raw || DEFAULT_API_BASE).trim().replace(/\/+$/, "");
  return trimmed.replace(/(?:\/api\/v1)+$/i, "").replace(/\/+$/, "") || DEFAULT_API_BASE;
}

/**
 * Join a normalized backend origin with an API path safely.
 */
export function buildApiUrl(base: string, path: string): string {
  const cleanBase = normalizeApiBase(base);
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  return `${cleanBase}${cleanPath}`;
}

/**
 * Validate an external resource URL, allowing only http:// and https://.
 * Returns the normalized URL string or null if invalid/unsafe.
 */
export function validateExternalUrl(raw?: string | null): string | null {
  const trimmed = (raw || "").trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}
