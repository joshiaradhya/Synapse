import type { NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";

const ALLOWED_PARAMS = new Set(["skip", "limit", "module", "action"]);

export async function GET(request: NextRequest) {
  const forwarded = new URLSearchParams();
  for (const [key, value] of request.nextUrl.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key) && value !== "") {
      forwarded.set(key, value);
    }
  }
  const query = forwarded.toString();
  const path = query ? `/activity/?${query}` : "/activity/";
  return proxyAuthenticatedRequest(request, path, { method: "GET" });
}
