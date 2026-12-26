import { NextResponse, type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

export async function GET(request: NextRequest) {
  return proxyAuthenticatedRequest(request, "/knowledge/collections", { method: "GET" });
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

  return proxyAuthenticatedRequest(request, "/knowledge/collections", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
