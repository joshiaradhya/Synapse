const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isAutomationEnqueuePath(method: string, path: string[]): boolean {
  return method.toUpperCase() === "POST" && path.length === 3 &&
    path[0] === "automations" && /^\d+$/.test(path[1] ?? "") && path[2] === "executions";
}

export function isAutomationRetryPath(method: string, path: string[]): boolean {
  return method.toUpperCase() === "POST" && path.length === 5 &&
    path[0] === "automations" && /^\d+$/.test(path[1] ?? "") &&
    path[2] === "executions" && /^\d+$/.test(path[3] ?? "") && path[4] === "retry";
}

export function isAutomationIdempotentPath(method: string, path: string[]): boolean {
  return isAutomationEnqueuePath(method, path) || isAutomationRetryPath(method, path);
}

export function validateIdempotencyKey(value: string | null): string | null {
  if (value === null || !UUID_PATTERN.test(value)) return null;
  return value.toLowerCase();
}

export function safeExecutionResponseHeaders(
  location: string | null,
  replayed: string | null
): Record<string, string> {
  const headers: Record<string, string> = {};
  if (location && /^\/automations\/\d+\/executions\/\d+$/.test(location)) {
    headers.Location = location;
  }
  if (replayed === "true") headers["Idempotency-Replayed"] = "true";
  return headers;
}
