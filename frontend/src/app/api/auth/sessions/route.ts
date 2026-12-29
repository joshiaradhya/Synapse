import { type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

export async function GET(request: NextRequest) {
  return proxyAuthenticatedRequest(request, "/auth/sessions", { method: "GET" });
}

export async function POST(request: NextRequest) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;
  return proxyAuthenticatedRequest(request, "/auth/sessions/revoke-others", { method: "POST" });
}
