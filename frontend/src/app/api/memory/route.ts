import { NextResponse, type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

const ALLOWED_LIST_PARAMS = new Set(["skip", "limit", "category", "is_archived"]);

export async function GET(request: NextRequest) {
  const forwarded = new URLSearchParams();
  for (const [key, value] of request.nextUrl.searchParams.entries()) {
    if (ALLOWED_LIST_PARAMS.has(key) && value !== "") {
      forwarded.set(key, value);
    }
  }
  const query = forwarded.toString();
  const path = query ? `/memory/?${query}` : "/memory/";

  return proxyAuthenticatedRequest(request, path, { method: "GET" });
}

export async function POST(request: NextRequest) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 });
  }

  return proxyAuthenticatedRequest(request, "/memory/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
