import { NextResponse, type NextRequest } from "next/server";
import { clearSessionCookie } from "@/lib/server/backend";
import { clearCsrfCookie, verifyCsrf } from "@/lib/server/csrf";

export async function POST(request: NextRequest) {
  const csrfError = verifyCsrf(request);
  if (csrfError) return csrfError;

  const response = NextResponse.json({ authenticated: false }, { status: 200 });
  clearSessionCookie(response, request);
  clearCsrfCookie(response, request);
  return response;
}
