export const SESSION_COOKIE_NAME = "synapse_session";
export const CSRF_COOKIE_NAME = "synapse_csrf";
export const CSRF_HEADER_NAME = "x-csrf-token";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
export const DEFAULT_SESSION_MAX_AGE_SECONDS = 30 * 60;
export const CSRF_MAX_AGE_SECONDS = 24 * 60 * 60;

export function getBackendBaseUrl(): string {
  const configured = process.env.SYNAPSE_API_BASE_URL?.trim();
  const raw = configured && configured.length > 0 ? configured : DEFAULT_API_BASE_URL;
  return raw.replace(/\/+$/, "");
}

export function isProduction(): boolean {
  return process.env.NODE_ENV === "production";
}

/**
 * Decode JWT payload `exp` WITHOUT trusting signature (used solely to align cookie maxAge;
 * FastAPI always performs authoritative JWT signature and expiration validation).
 */
export function getJwtMaxAgeSeconds(token: string): number {
  const parts = token.split(".");
  if (parts.length !== 3 || !parts[1]) return DEFAULT_SESSION_MAX_AGE_SECONDS;

  try {
    const json = Buffer.from(parts[1], "base64url").toString("utf8");
    const payload = JSON.parse(json) as { exp?: unknown };
    if (typeof payload.exp === "number" && Number.isFinite(payload.exp)) {
      const remaining = Math.floor(payload.exp - Date.now() / 1000);
      return remaining > 0 ? remaining : 0;
    }
  } catch {
    return DEFAULT_SESSION_MAX_AGE_SECONDS;
  }

  return DEFAULT_SESSION_MAX_AGE_SECONDS;
}
