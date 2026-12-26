import { NextResponse, type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

const ALLOWED_PARAMS = new Set(["skip", "limit", "collection_id", "topic", "q"]);

export async function GET(request: NextRequest) {
  const forwarded = new URLSearchParams();
  for (const [key, value] of request.nextUrl.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key) && value !== "") {
      forwarded.set(key, value);
    }
  }
  const query = forwarded.toString();
  const path = query ? `/knowledge/entries?${query}` : "/knowledge/entries";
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

  return proxyAuthenticatedRequest(request, "/knowledge/entries", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
