import { NextResponse, type NextRequest } from "next/server";
import { backendFetch, parseJsonSafe } from "@/lib/server/backend";
import { setCsrfCookie, verifySameOrigin } from "@/lib/server/csrf";

export async function POST(request: NextRequest) {
  const originError = verifySameOrigin(request);
  if (originError) return originError;

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request body" }, { status: 400 });
  }

  let upstream: Response;
  try {
    upstream = await backendFetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    return NextResponse.json(
      { detail: "Synapse backend is unreachable. Confirm FastAPI is running." },
      { status: 502 }
    );
  }

  const data = await parseJsonSafe(upstream);
  const response = NextResponse.json(data, { status: upstream.status });
  if (upstream.ok) {
    setCsrfCookie(response);
  }
  return response;
}
