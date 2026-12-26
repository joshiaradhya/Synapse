import type { NextRequest } from "next/server";

export const SESSION_COOKIE_NAME = "synapse_session";
export const CSRF_COOKIE_NAME = "synapse_csrf";
export const CSRF_HEADER_NAME = "x-csrf-token";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
export const DEFAULT_SESSION_MAX_AGE_SECONDS = 30 * 60;
export const CSRF_MAX_AGE_SECONDS = 24 * 60 * 60;

export function getBackendBaseUrl(): string {
  const configured = process.env.SYNAPSE_API_BASE_URL?.trim();
  const raw = configured && configured.length > 0 ? configured : DEFAULT_API_BASE_URL;
  let parsed: URL;
  try { parsed = new URL(raw); } catch { throw new Error("SYNAPSE_API_BASE_URL must be a valid absolute URL"); }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("SYNAPSE_API_BASE_URL must use HTTP or HTTPS");
  }
  if (isProduction() && parsed.protocol !== "https:") {
    throw new Error("SYNAPSE_API_BASE_URL must use HTTPS in production");
  }
  return raw.replace(/\/+$/, "");
}

export function isProduction(): boolean {
  return process.env.NODE_ENV === "production";
}

function isLoopbackHost(host: string): boolean {
  const bare = host.split(":")[0]?.toLowerCase() ?? "";
  return bare === "localhost" || bare === "127.0.0.1" || bare === "::1" || host.startsWith("[::1]");
}

/**
 * Determine whether cookies should carry the `Secure` attribute.
 * Always true in production HTTPS; false only when explicitly overridden or serving
 * loopback HTTP during local development / `next start` smoke testing.
 */
export function shouldUseSecureCookies(request?: NextRequest): boolean {
  const explicit = process.env.SYNAPSE_COOKIE_SECURE?.trim().toLowerCase();
  if (explicit === "true") return true;
  if (explicit === "false") {
    if (isProduction()) throw new Error("SYNAPSE_COOKIE_SECURE cannot be false in production");
    return false;
  }

  if (request) {
    const forwardedProto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim().toLowerCase();
    const proto = forwardedProto || request.nextUrl.protocol.replace(":", "").toLowerCase();
    if (proto === "https") return true;

    const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host") ?? request.nextUrl.host;
    if (!isProduction() && proto === "http" && isLoopbackHost(host)) {
      return false;
    }
  }

  return isProduction();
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
