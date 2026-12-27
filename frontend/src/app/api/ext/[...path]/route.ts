import { NextResponse, type NextRequest } from "next/server";
import { proxyAuthenticatedRequest } from "@/lib/server/backend";
import { verifyCsrf } from "@/lib/server/csrf";
import { isAutomationEnqueuePath, validateIdempotencyKey } from "@/lib/server/automation-idempotency";

const ALLOWED_MODULES = new Set([
  "research",
  "learning",
  "integrations",
  "automations",
  "settings",
]);

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  if (!path || path.length === 0 || !ALLOWED_MODULES.has(path[0] ?? "")) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  if (path.some((seg) => !seg || seg === "." || seg === ".." || !/^[a-zA-Z0-9_-]+$/.test(seg))) {
    return NextResponse.json({ detail: "Invalid path segment" }, { status: 400 });
  }

  const method = request.method.toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const csrfError = verifyCsrf(request);
    if (csrfError) {
      if (isAutomationEnqueuePath(method, path)) {
        return NextResponse.json(
          { error_category: "csrf_failed", detail: "Request verification failed." },
          { status: 403 }
        );
      }
      return csrfError;
    }
  }

  const basePath = `/${path.join("/")}`;
  const needsTrailingSlash =
    path.length === 1 && (path[0] === "integrations" || path[0] === "automations" || path[0] === "settings");
  const normalizedPath = needsTrailingSlash ? `${basePath}/` : basePath;
  const search = request.nextUrl.searchParams.toString();
  const target = search ? `${normalizedPath}?${search}` : normalizedPath;

  let body: string | undefined;
  const headers: Record<string, string> = {};
  if (isAutomationEnqueuePath(method, path)) {
    const key = validateIdempotencyKey(request.headers.get("idempotency-key"));
    if (key) headers["Idempotency-Key"] = key;
    else if (request.headers.has("idempotency-key")) {
      return NextResponse.json(
        { error_category: "invalid_idempotency_key", detail: "A valid UUID Idempotency-Key header is required." },
        { status: 422 }
      );
    }
  }
  if (method === "POST" || method === "PATCH" || method === "PUT") {
    const text = await request.text();
    if (text) {
      body = text;
      headers["Content-Type"] = "application/json";
    }
  }

  return proxyAuthenticatedRequest(request, target, { method, headers, body });
}

export const GET = handleProxy;
export const POST = handleProxy;
export const PATCH = handleProxy;
export const PUT = handleProxy;
export const DELETE = handleProxy;
