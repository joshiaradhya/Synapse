import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import {
  getBackendBaseUrl,
  getJwtMaxAgeSeconds,
  SESSION_COOKIE_NAME,
  shouldUseSecureCookies,
} from "@/lib/server/config";
import type { User } from "@/types/api";
import { parseJsonSafe } from "@/lib/server/safe-upstream";
import { safeExecutionResponseHeaders } from "@/lib/server/automation-idempotency";

const REQUEST_ID_RE = /^[A-Za-z0-9._-]{1,64}$/;
function requestIdFor(request: NextRequest): string {
  const incoming = request.headers.get("x-request-id");
  return incoming && REQUEST_ID_RE.test(incoming) ? incoming : crypto.randomUUID();
}

export function setSessionCookie(
  response: NextResponse,
  accessToken: string,
  request?: NextRequest
): void {
  const maxAge = getJwtMaxAgeSeconds(accessToken);
  response.cookies.set({
    name: SESSION_COOKIE_NAME,
    value: accessToken,
    httpOnly: true,
    sameSite: "lax",
    secure: shouldUseSecureCookies(request),
    path: "/",
    maxAge,
  });
}

export function clearSessionCookie(response: NextResponse, request?: NextRequest): void {
  response.cookies.set({
    name: SESSION_COOKIE_NAME,
    value: "",
    httpOnly: true,
    sameSite: "lax",
    secure: shouldUseSecureCookies(request),
    path: "/",
    maxAge: 0,
  });
}

export async function backendFetch(
  path: string,
  init: RequestInit = {},
  token?: string
): Promise<Response> {
  const url = `${getBackendBaseUrl()}${path}`;
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  return fetch(url, {
    ...init,
    headers,
    cache: "no-store",
  });
}

export { parseJsonSafe };

/** Forward a protected BFF request with the HttpOnly session cookie as Bearer JWT. */
export async function proxyAuthenticatedRequest(
  request: NextRequest,
  backendPath: string,
  init: RequestInit = {}
): Promise<NextResponse> {
  const requestId = requestIdFor(request);
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!token) {
    const response = NextResponse.json({ detail: "Authentication required" }, { status: 401 });
    response.headers.set("X-Request-ID", requestId);
    response.headers.set("Cache-Control", "private, no-store");
    return response;
  }

  let upstream: Response;
  try {
    const headers = new Headers(init.headers);
    headers.set("X-Request-ID", requestId);
    upstream = await backendFetch(backendPath, { ...init, headers }, token);
  } catch (error) {
    console.error(JSON.stringify({ event: "bff_upstream_unavailable", service: "synapse-web", environment: process.env.NODE_ENV ?? "development", request_id: requestId, error_category: error instanceof Error ? error.name : "UnknownError" }));
    const response = NextResponse.json(
      { detail: "Synapse backend is unreachable. Confirm FastAPI is running." },
      { status: 502 }
    );
    response.headers.set("X-Request-ID", requestId);
    response.headers.set("Cache-Control", "private, no-store");
    return response;
  }

  if (upstream.status === 204 || upstream.status === 205 || upstream.status === 304) {
    const response = new NextResponse(null, { status: upstream.status });
    response.headers.set("X-Request-ID", requestId);
    response.headers.set("Cache-Control", "private, no-store");
    return response;
  }

  const data = await parseJsonSafe(upstream);
  const response = NextResponse.json(data, { status: upstream.status });
  response.headers.set("X-Request-ID", requestId);
  response.headers.set("Cache-Control", "private, no-store");
  for (const [name, value] of Object.entries(safeExecutionResponseHeaders(
    upstream.headers.get("location"), upstream.headers.get("idempotency-replayed")
  ))) {
    response.headers.set(name, value);
  }

  if (upstream.status === 401) {
    clearSessionCookie(response, request);
  }

  return response;
}

/** Server Component helper: validate current session against FastAPI GET /auth/me. */
export async function getServerSessionUser(): Promise<User | null> {
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!token) return null;

  try {
    const response = await backendFetch("/auth/me", { method: "GET" }, token);
    if (!response.ok) return null;
    const data = (await response.json()) as User;
    if (typeof data?.id === "number" && typeof data?.email === "string") {
      return data;
    }
    return null;
  } catch {
    return null;
  }
}

export function parsePositiveIntId(raw: string): number | null {
  if (!/^\d+$/.test(raw)) return null;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isSafeInteger(parsed) || parsed <= 0) return null;
  return parsed;
}
