import { randomBytes, timingSafeEqual } from "crypto";
import { NextResponse, type NextRequest } from "next/server";
import {
  CSRF_COOKIE_NAME,
  CSRF_HEADER_NAME,
  CSRF_MAX_AGE_SECONDS,
  shouldUseSecureCookies,
} from "@/lib/server/config";

export function generateCsrfToken(): string {
  return randomBytes(32).toString("hex");
}

export function setCsrfCookie(
  response: NextResponse,
  tokenOrRequest?: string | NextRequest,
  maybeRequest?: NextRequest
): string {
  const token = typeof tokenOrRequest === "string" ? tokenOrRequest : undefined;
  const request = typeof tokenOrRequest === "string" ? maybeRequest : tokenOrRequest;
  const value = token ?? generateCsrfToken();
  response.cookies.set({
    name: CSRF_COOKIE_NAME,
    value,
    httpOnly: false, // Intentionally readable by same-origin client for double-submit header
    sameSite: "lax",
    secure: shouldUseSecureCookies(request),
    path: "/",
    maxAge: CSRF_MAX_AGE_SECONDS,
  });
  return value;
}

export function clearCsrfCookie(response: NextResponse, request?: NextRequest): void {
  response.cookies.set({
    name: CSRF_COOKIE_NAME,
    value: "",
    httpOnly: false,
    sameSite: "lax",
    secure: shouldUseSecureCookies(request),
    path: "/",
    maxAge: 0,
  });
}

function getExpectedHost(request: NextRequest): string | null {
  return request.headers.get("x-forwarded-host") ?? request.headers.get("host");
}

/** Reject state-changing requests whose Origin (when present) does not match this host. */
export function verifySameOrigin(request: NextRequest): NextResponse | null {
  const origin = request.headers.get("origin");
  if (!origin) return null;

  const expectedHost = getExpectedHost(request);
  if (!expectedHost) {
    return NextResponse.json({ detail: "Unable to verify request origin" }, { status: 403 });
  }

  try {
    const parsedOrigin = new URL(origin);
    if (parsedOrigin.host !== expectedHost) {
      return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
    }
  } catch {
    return NextResponse.json({ detail: "Invalid request origin" }, { status: 403 });
  }

  return null;
}

/** Verify both same-origin and double-submit CSRF token for authenticated mutations. */
export function verifyCsrf(request: NextRequest): NextResponse | null {
  const originError = verifySameOrigin(request);
  if (originError) return originError;

  const cookieToken = request.cookies.get(CSRF_COOKIE_NAME)?.value;
  const headerToken = request.headers.get(CSRF_HEADER_NAME);

  if (!cookieToken || !headerToken) {
    return NextResponse.json({ detail: "Missing CSRF token" }, { status: 403 });
  }

  const cookieBuf = Buffer.from(cookieToken, "utf8");
  const headerBuf = Buffer.from(headerToken, "utf8");
  if (cookieBuf.length !== headerBuf.length || !timingSafeEqual(cookieBuf, headerBuf)) {
    return NextResponse.json({ detail: "Invalid CSRF token" }, { status: 403 });
  }

  return null;
}
