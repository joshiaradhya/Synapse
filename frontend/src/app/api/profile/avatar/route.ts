import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, clearSessionCookie } from "@/lib/server/backend";
import { SESSION_COOKIE_NAME } from "@/lib/server/config";
import { verifyCsrf } from "@/lib/server/csrf";

const MAX_REQUEST_BYTES = 2_300_000;
const ALLOWED_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);

async function handle(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Authentication required." }, { status: 401 });
  if (request.method !== "GET" && request.method !== "HEAD") {
    const csrfError = verifyCsrf(request);
    if (csrfError) return csrfError;
  }

  const headers = new Headers();
  let body: ArrayBuffer | undefined;
  if (request.method === "PUT") {
    const contentLength = Number(request.headers.get("content-length") ?? 0);
    if (contentLength > MAX_REQUEST_BYTES) return NextResponse.json({ detail: "Profile images must be 2 MB or smaller." }, { status: 413 });
    const contentType = request.headers.get("content-type");
    if (!contentType?.toLowerCase().startsWith("multipart/form-data;")) {
      return NextResponse.json({ detail: "A multipart image upload is required." }, { status: 415 });
    }
    const reader = request.body?.getReader();
    if (!reader) return NextResponse.json({ detail: "An image is required." }, { status: 400 });
    const chunks: Uint8Array[] = [];
    let total = 0;
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        total += value.byteLength;
        if (total > MAX_REQUEST_BYTES) {
          await reader.cancel();
          return NextResponse.json({ detail: "Profile images must be 2 MB or smaller." }, { status: 413 });
        }
        chunks.push(value);
      }
    } finally {
      reader.releaseLock();
    }
    const joined = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) { joined.set(chunk, offset); offset += chunk.byteLength; }
    body = joined.buffer;
    headers.set("Content-Type", contentType);
  }

  let upstream: Response;
  try {
    upstream = await backendFetch("/profile/avatar", { method: request.method, headers, body }, token);
  } catch {
    return NextResponse.json({ detail: "Profile image service is unavailable." }, { status: 502 });
  }

  if (upstream.status === 200 && request.method === "GET") {
    const mediaType = upstream.headers.get("content-type")?.split(";")[0]?.toLowerCase() ?? "";
    if (!ALLOWED_IMAGE_TYPES.has(mediaType)) return NextResponse.json({ detail: "Profile image is unavailable." }, { status: 502 });
    return new NextResponse(await upstream.arrayBuffer(), {
      status: 200,
      headers: { "Content-Type": mediaType, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" },
    });
  }

  if (upstream.status === 204) return new NextResponse(null, { status: 204 });
  let detail = "Profile image request could not be completed.";
  if (upstream.status === 404) detail = "Profile image not found.";
  else if (upstream.status === 413) detail = "Profile images must be 2 MB or smaller.";
  else if (upstream.status === 415) detail = "Use a PNG, JPEG, or WebP image.";
  else if (upstream.status === 401) detail = "Authentication required.";
  const response = NextResponse.json({ detail }, { status: upstream.status });
  if (upstream.status === 401) clearSessionCookie(response, request);
  return response;
}

export const GET = handle;
export const PUT = handle;
export const DELETE = handle;
