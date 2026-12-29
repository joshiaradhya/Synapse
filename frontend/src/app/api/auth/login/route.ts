import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, parseJsonSafe, setSessionCookie } from "@/lib/server/backend";
import { withNoStore } from "@/lib/server/cache-headers";
import { setCsrfCookie, verifySameOrigin } from "@/lib/server/csrf";
import type { User } from "@/types/api";

export async function POST(request: NextRequest) {
  const originError = verifySameOrigin(request);
  if (originError) return withNoStore(originError);

  let body: { email?: unknown; password?: unknown };
  try {
    body = (await request.json()) as { email?: unknown; password?: unknown };
  } catch {
    return withNoStore(NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 }));
  }

  const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
  const password = typeof body.password === "string" ? body.password : "";

  if (!email || !password) {
    return withNoStore(NextResponse.json({ detail: "Email and password are required" }, { status: 422 }));
  }

  const formBody = new URLSearchParams({
    username: email,
    password,
  });

  let loginRes: Response;
  try {
    loginRes = await backendFetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: formBody.toString(),
    });
  } catch {
    return withNoStore(NextResponse.json(
      { detail: "Synapse backend is unreachable. Confirm FastAPI is running." },
      { status: 502 }
    ));
  }

  if (!loginRes.ok) {
    const errorData = await parseJsonSafe(loginRes);
    return withNoStore(NextResponse.json(errorData, { status: loginRes.status }));
  }

  const tokenPayload = (await loginRes.json()) as { access_token?: unknown };
  if (typeof tokenPayload.access_token !== "string" || tokenPayload.access_token.length === 0) {
    return withNoStore(NextResponse.json({ detail: "Invalid authentication response from server" }, { status: 502 }));
  }

  let user: User | null = null;
  try {
    const meRes = await backendFetch("/auth/me", { method: "GET" }, tokenPayload.access_token);
    if (meRes.ok) {
      user = (await meRes.json()) as User;
    }
  } catch {
    user = null;
  }

  // Never expose access_token in response body; store strictly in HttpOnly cookie.
  const response = withNoStore(NextResponse.json({ authenticated: true, user }, { status: 200 }));
  setSessionCookie(response, tokenPayload.access_token, request);
  setCsrfCookie(response, request);
  return response;
}
