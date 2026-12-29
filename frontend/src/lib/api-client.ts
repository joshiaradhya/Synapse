import type { FastAPIValidationIssue } from "@/types/api";

const CSRF_COOKIE_NAME = "synapse_csrf";
const CSRF_HEADER_NAME = "x-csrf-token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export class ApiClientError extends Error {
  readonly status: number;
  readonly fieldErrors: Record<string, string>;

  constructor(message: string, status: number, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${CSRF_COOKIE_NAME}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

function parseApiError(status: number, payload: unknown): ApiClientError {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim().length > 0) {
      return new ApiClientError(detail, status);
    }

    if (Array.isArray(detail)) {
      const fieldErrors: Record<string, string> = {};
      const messages: string[] = [];

      for (const item of detail as FastAPIValidationIssue[]) {
        if (item && typeof item.msg === "string") {
          const field = Array.isArray(item.loc)
            ? String(item.loc[item.loc.length - 1] ?? "")
            : "";
          if (field && !fieldErrors[field]) {
            fieldErrors[field] = item.msg;
          }
          messages.push(field ? `${field}: ${item.msg}` : item.msg);
        }
      }

      if (messages.length > 0) {
        return new ApiClientError(messages.join(" · "), status, fieldErrors);
      }
    }
  }

  return new ApiClientError(`Request failed (${status})`, status);
}

export interface ApiResponse<T> {
  data: T;
  status: number;
  headers: Headers;
}

export async function apiRequestWithMetadata<T>(path: string, init: RequestInit = {}): Promise<ApiResponse<T>> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);

  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body !== undefined && !headers.has("Content-Type") && !isFormData) {
    headers.set("Content-Type", "application/json");
  }

  if (MUTATING_METHODS.has(method)) {
    const csrfToken = readCsrfCookie();
    if (csrfToken && !headers.has(CSRF_HEADER_NAME)) {
      headers.set(CSRF_HEADER_NAME, csrfToken);
    }
  }

  const response = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: "same-origin",
  });

  if (response.status === 204) {
    return { data: undefined as T, status: response.status, headers: response.headers };
  }

  let payload: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { detail: text };
    }
  }

  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event("synapse:session-invalid"));
    }
    throw parseApiError(response.status, payload);
  }

  return { data: payload as T, status: response.status, headers: response.headers };
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await apiRequestWithMetadata<T>(path, init)).data;
}
