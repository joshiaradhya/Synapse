import { apiRequest } from "@/lib/api-client";
import type { SessionResponse, User } from "@/types/api";

export async function registerUser(email: string, password: string): Promise<User> {
  return apiRequest<User>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ email: email.trim(), password }),
  });
}

export async function loginUser(email: string, password: string): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email: email.trim(), password }),
  });
}

export async function logoutUser(): Promise<void> {
  await apiRequest<{ authenticated: false }>("/api/auth/logout", {
    method: "POST",
  });
}

export async function fetchSession(): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/api/auth/session", {
    method: "GET",
  });
}
