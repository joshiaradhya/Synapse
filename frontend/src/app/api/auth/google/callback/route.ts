import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, setSessionCookie } from "@/lib/server/backend";
import { withNoStore } from "@/lib/server/cache-headers";
import { setCsrfCookie } from "@/lib/server/csrf";
import { shouldUseSecureCookies } from "@/lib/server/config";
import {
  clearGoogleFlowCookies,
  GOOGLE_NONCE_COOKIE,
  GOOGLE_STATE_COOKIE,
  GOOGLE_VERIFIER_COOKIE,
  googleOAuthConfig,
  verifyGoogleState,
} from "@/lib/server/google-oauth";

export const runtime = "nodejs";

function failed(request: NextRequest, reason = "failed") {
  const response = withNoStore(NextResponse.redirect(new URL(`/login?google=${reason}`, request.url)));
  clearGoogleFlowCookies(response, shouldUseSecureCookies(request));
  return response;
}

export async function GET(request: NextRequest) {
  const config = googleOAuthConfig();
  if (!config) return failed(request, "unavailable");
  const params = request.nextUrl.searchParams;
  const code = params.get("code");
  const returnedState = params.get("state");
  const expectedState = request.cookies.get(GOOGLE_STATE_COOKIE)?.value;
  const nonce = request.cookies.get(GOOGLE_NONCE_COOKIE)?.value;
  const verifier = request.cookies.get(GOOGLE_VERIFIER_COOKIE)?.value;
  if (params.has("error") || !code || !returnedState || !expectedState || !nonce || !verifier
    || !verifyGoogleState(returnedState, expectedState, nonce, verifier, config.clientSecret)) return failed(request);

  try {
    const form = new URLSearchParams({
      code,
      client_id: config.clientId,
      client_secret: config.clientSecret,
      redirect_uri: config.redirectUri,
      grant_type: "authorization_code",
      code_verifier: verifier,
    });
    const tokenResponse = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10_000),
    });
    if (!tokenResponse.ok) return failed(request);
    const providerTokens = await tokenResponse.json() as { id_token?: unknown };
    if (typeof providerTokens.id_token !== "string" || providerTokens.id_token.length > 8192) return failed(request);

    const loginResponse = await backendFetch("/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id_token: providerTokens.id_token, nonce }),
    });
    if (!loginResponse.ok) return failed(request);
    const appToken = await loginResponse.json() as { access_token?: unknown };
    if (typeof appToken.access_token !== "string" || appToken.access_token.length === 0) return failed(request);

    const meResponse = await backendFetch("/auth/me", { method: "GET" }, appToken.access_token);
    if (!meResponse.ok) return failed(request);
    const user = await meResponse.json() as { id?: unknown; email?: unknown };
    if (typeof user.id !== "number" || typeof user.email !== "string") return failed(request);

    let landingPage = "/home";
    try {
      const settingsResponse = await backendFetch("/settings/", { method: "GET" }, appToken.access_token);
      if (settingsResponse.ok) {
        const userSettings = await settingsResponse.json() as { default_landing_page?: unknown };
        const allowed = new Set(["home", "tasks-goals", "research", "learning", "automations"]);
        if (typeof userSettings.default_landing_page === "string" && allowed.has(userSettings.default_landing_page)) {
          landingPage = `/${userSettings.default_landing_page}`;
        }
      }
    } catch {
      // The default landing route remains available if preferences cannot be read.
    }
    const response = withNoStore(NextResponse.redirect(new URL(landingPage, request.url)));
    clearGoogleFlowCookies(response, shouldUseSecureCookies(request));
    setSessionCookie(response, appToken.access_token, request);
    setCsrfCookie(response, request);
    return response;
  } catch {
    return failed(request);
  }
}
