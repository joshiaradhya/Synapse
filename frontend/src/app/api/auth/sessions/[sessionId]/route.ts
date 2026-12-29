import { type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ sessionId: string }> },
) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;
  const { sessionId } = await context.params;
  if (!/^[A-Za-z0-9_-]{32,64}$/.test(sessionId)) {
    return Response.json({ detail: "Session not found" }, { status: 404 });
  }
  return proxyAuthenticatedRequest(request, `/auth/sessions/${sessionId}`, { method: "DELETE" });
}
