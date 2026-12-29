import { randomBytes, createHash } from "node:crypto";
import { NextResponse, type NextRequest } from "next/server";
import { googleOAuthConfig, setGoogleFlowCookies } from "@/lib/server/google-oauth";
import { withNoStore } from "@/lib/server/cache-headers";
import { shouldUseSecureCookies } from "@/lib/server/config";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const config = googleOAuthConfig();
  if (!config) return withNoStore(NextResponse.redirect(new URL("/login?google=unavailable", request.url)));

  const state = randomBytes(32).toString("base64url");
  const nonce = randomBytes(32).toString("base64url");
  const verifier = randomBytes(48).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  const authorizationUrl = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  authorizationUrl.search = new URLSearchParams({
    client_id: config.clientId,
    redirect_uri: config.redirectUri,
    response_type: "code",
    scope: "openid email",
    state,
    nonce,
    code_challenge: challenge,
    code_challenge_method: "S256",
    prompt: "select_account",
  }).toString();

  const response = withNoStore(NextResponse.redirect(authorizationUrl));
  setGoogleFlowCookies(response, {
    state, nonce, verifier, clientSecret: config.clientSecret,
  }, shouldUseSecureCookies(request));
  return response;
}
