import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, clearSessionCookie } from "@/lib/server/backend";
import { withNoStore } from "@/lib/server/cache-headers";
import { clearCsrfCookie, verifyCsrf } from "@/lib/server/csrf";
import { SESSION_COOKIE_NAME } from "@/lib/server/config";
import { isRevocationConfirmed } from "@/lib/server/logout";

export async function POST(request: NextRequest) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return withNoStore(csrfError);

  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  let revocationConfirmed = !token;
  if (token) {
    try {
      const upstream = await backendFetch("/auth/logout", { method: "POST" }, token);
      let payload: unknown = null;
      if (upstream.ok) {
        try {
          payload = await upstream.json();
        } catch {
          payload = null;
        }
      }
      revocationConfirmed = isRevocationConfirmed(upstream.status, payload);
    } catch {
      revocationConfirmed = false;
    }
  }
  const response = withNoStore(NextResponse.json(
    { authenticated: false, revocation_confirmed: revocationConfirmed },
    { status: revocationConfirmed ? 200 : 502 },
  ));
  clearSessionCookie(response, request);
  clearCsrfCookie(response, request);
  return response;
}
