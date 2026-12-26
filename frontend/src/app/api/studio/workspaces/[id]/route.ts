import { NextResponse, type NextRequest } from "next/server";
import { parsePositiveIntId, proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(request: NextRequest, context: RouteContext) {
  const { id } = await context.params;
  const workspaceId = parsePositiveIntId(id);
  if (workspaceId === null) {
    return NextResponse.json({ detail: "Invalid workspace ID" }, { status: 400 });
  }
  return proxyAuthenticatedRequest(request, `/studio/workspaces/${workspaceId}`, { method: "GET" });
}

export async function PATCH(request: NextRequest, context: RouteContext) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;

  const { id } = await context.params;
  const workspaceId = parsePositiveIntId(id);
  if (workspaceId === null) {
    return NextResponse.json({ detail: "Invalid workspace ID" }, { status: 400 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 });
  }

  return proxyAuthenticatedRequest(request, `/studio/workspaces/${workspaceId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function DELETE(request: NextRequest, context: RouteContext) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;

  const { id } = await context.params;
  const workspaceId = parsePositiveIntId(id);
  if (workspaceId === null) {
    return NextResponse.json({ detail: "Invalid workspace ID" }, { status: 400 });
  }
  return proxyAuthenticatedRequest(request, `/studio/workspaces/${workspaceId}`, {
    method: "DELETE",
  });
}
