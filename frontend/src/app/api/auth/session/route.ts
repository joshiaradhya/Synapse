import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, clearSessionCookie } from "@/lib/server/backend";
import { withNoStore } from "@/lib/server/cache-headers";
import { CSRF_COOKIE_NAME, SESSION_COOKIE_NAME } from "@/lib/server/config";
import { setCsrfCookie } from "@/lib/server/csrf";
import type { User } from "@/types/api";

export async function GET(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!token) {
    const res = withNoStore(NextResponse.json({ authenticated: false, user: null }, { status: 200 }));
    if (!request.cookies.get(CSRF_COOKIE_NAME)?.value) {
      setCsrfCookie(res, request);
    }
    return res;
  }

  let upstream: Response;
  try {
    upstream = await backendFetch("/auth/me", { method: "GET" }, token);
  } catch {
    return withNoStore(NextResponse.json(
      { detail: "Synapse backend is unreachable. Confirm FastAPI is running." },
      { status: 502 }
    ));
  }

  if (!upstream.ok) {
    const res = withNoStore(NextResponse.json({ authenticated: false, user: null }, { status: 200 }));
    if (upstream.status === 401) {
      clearSessionCookie(res, request);
    }
    return res;
  }

  const user = (await upstream.json()) as User;
  const res = withNoStore(NextResponse.json({ authenticated: true, user }, { status: 200 }));
  if (!request.cookies.get(CSRF_COOKIE_NAME)?.value) {
    setCsrfCookie(res, request);
  }
  return res;
}
