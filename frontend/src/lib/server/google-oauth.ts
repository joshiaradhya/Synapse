import { createHmac, timingSafeEqual } from "node:crypto";
import type { NextResponse } from "next/server";

export const GOOGLE_STATE_COOKIE = "synapse_google_state";
export const GOOGLE_NONCE_COOKIE = "synapse_google_nonce";
export const GOOGLE_VERIFIER_COOKIE = "synapse_google_verifier";
const MAX_AGE = 600;

export function googleOAuthConfig() {
  const clientId = process.env.SYNAPSE_GOOGLE_CLIENT_ID?.trim();
  const clientSecret = process.env.SYNAPSE_GOOGLE_CLIENT_SECRET?.trim();
  const redirectUri = process.env.SYNAPSE_GOOGLE_REDIRECT_URI?.trim();
  if (!clientId || !clientSecret || !redirectUri) return null;
  let redirect: URL;
  try { redirect = new URL(redirectUri); } catch { return null; }
  if ((redirect.protocol !== "http:" && redirect.protocol !== "https:")
    || redirect.pathname !== "/api/auth/google/callback"
    || redirect.search || redirect.hash
    || (process.env.NODE_ENV === "production" && redirect.protocol !== "https:")) return null;
  return { clientId, clientSecret, redirectUri };
}

export function setGoogleFlowCookies(response: NextResponse, values: {
  state: string; nonce: string; verifier: string; clientSecret: string;
}, secure: boolean) {
  const signature = signGoogleState(values.state, values.nonce, values.verifier, values.clientSecret);
  for (const [name, value] of [
    [GOOGLE_STATE_COOKIE, `${values.state}.${signature}`],
    [GOOGLE_NONCE_COOKIE, values.nonce],
    [GOOGLE_VERIFIER_COOKIE, values.verifier],
  ] as const) {
    response.cookies.set({ name, value, httpOnly: true, sameSite: "lax", secure, path: "/api/auth/google", maxAge: MAX_AGE });
  }
}

export function signGoogleState(state: string, nonce: string, verifier: string, clientSecret: string): string {
  return createHmac("sha256", clientSecret)
    .update(`${state}\n${nonce}\n${verifier}`)
    .digest("base64url");
}

export function verifyGoogleState(
  returnedState: string,
  signedStateCookie: string,
  nonce: string,
  verifier: string,
  clientSecret: string,
): boolean {
  const separator = signedStateCookie.lastIndexOf(".");
  if (separator < 1) return false;
  const cookieState = signedStateCookie.slice(0, separator);
  const signature = signedStateCookie.slice(separator + 1);
  const expected = signGoogleState(cookieState, nonce, verifier, clientSecret);
  const actualBytes = Buffer.from(signature);
  const expectedBytes = Buffer.from(expected);
  return cookieState === returnedState
    && actualBytes.length === expectedBytes.length
    && timingSafeEqual(actualBytes, expectedBytes);
}

export function clearGoogleFlowCookies(response: NextResponse, secure: boolean) {
  for (const name of [GOOGLE_STATE_COOKIE, GOOGLE_NONCE_COOKIE, GOOGLE_VERIFIER_COOKIE]) {
    response.cookies.set({ name, value: "", httpOnly: true, sameSite: "lax", secure, path: "/api/auth/google", maxAge: 0 });
  }
}
