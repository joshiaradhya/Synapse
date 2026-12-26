import { NextResponse, type NextRequest } from "next/server";
import { parsePositiveIntId, proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function POST(request: NextRequest, context: RouteContext) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;

  const { id } = await context.params;
  const workspaceId = parsePositiveIntId(id);
  if (workspaceId === null) {
    return NextResponse.json({ detail: "Invalid workspace ID" }, { status: 400 });
  }
  return proxyAuthenticatedRequest(request, `/studio/workspaces/${workspaceId}/duplicate`, {
    method: "POST",
  });
}
