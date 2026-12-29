import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, parseJsonSafe } from "@/lib/server/backend";
import { setCsrfCookie, verifySameOrigin } from "@/lib/server/csrf";

export async function POST(request: NextRequest) {
  const originError = verifySameOrigin(request);
  if (originError) return originError;

  let body: { email?: unknown; password?: unknown };
  try {
    body = (await request.json()) as { email?: unknown; password?: unknown };
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 });
  }

  const normalizedBody = {
    ...body,
    email: typeof body.email === "string" ? body.email.trim().toLowerCase() : body.email,
  };

  let upstream: Response;
  try {
    upstream = await backendFetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(normalizedBody),
    });
  } catch {
    return NextResponse.json(
      { detail: "Synapse backend is unreachable. Confirm FastAPI is running." },
      { status: 502 }
    );
  }

  const data = await parseJsonSafe(upstream);
  const response = NextResponse.json(data, { status: upstream.status });
  response.headers.set("Cache-Control", "no-store");
  if (upstream.ok) {
    setCsrfCookie(response, request);
  }
  return response;
}
