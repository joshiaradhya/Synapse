import type {
  AutomationExecutionAttempt,
  AutomationExecutionDetail,
  AutomationExecutionHistory,
  AutomationExecutionStatus,
} from "@/types/api";

export const EXECUTION_STATUSES: readonly AutomationExecutionStatus[] = [
  "queued", "running", "retrying", "succeeded", "failed", "cancelled",
];

export const EXECUTION_STATUS_PRESENTATION: Record<
  AutomationExecutionStatus,
  { label: string; variant: "default" | "primary" | "success" | "warning" | "error" }
> = {
  queued: { label: "Queued", variant: "warning" },
  running: { label: "Running", variant: "primary" },
  retrying: { label: "Retrying", variant: "warning" },
  succeeded: { label: "Succeeded", variant: "success" },
  failed: { label: "Failed", variant: "error" },
  cancelled: { label: "Cancelled", variant: "default" },
};

export function isTerminalExecution(status: AutomationExecutionStatus): boolean {
  return status === "succeeded" || status === "failed" || status === "cancelled";
}

export function canPollExecution(status: AutomationExecutionStatus | undefined, visibilityState: string): boolean {
  return visibilityState === "visible" && status !== undefined && !isTerminalExecution(status);
}

export function shouldResumeExecutionPolling(status: AutomationExecutionStatus | undefined, visibilityState: string): boolean {
  return canPollExecution(status, visibilityState);
}

export function scheduleExecutionPoll<T>(
  schedule: (callback: () => void, delayMs: number) => T,
  callback: () => void,
  status: AutomationExecutionStatus | undefined,
  visibilityState: string,
  delayMs: number,
): T | null {
  return canPollExecution(status, visibilityState) ? schedule(callback, delayMs) : null;
}

export function createExecutionPollGate() {
  let inFlight = false;
  return {
    begin(visibilityState: string, manual = false): boolean {
      if (inFlight || (!manual && visibilityState !== "visible")) return false;
      inFlight = true;
      return true;
    },
    finish(): void { inFlight = false; },
    get inFlight(): boolean { return inFlight; },
  };
}

export function shouldRefreshExecutionAfterAction(status: number): boolean {
  return status === 404 || status === 409;
}

export function restartExecutionHistory<T>(filters: T): { filters: T; cursorStack: (string | null)[] } {
  return { filters, cursorStack: [null] };
}

export function canCancelExecution(status: AutomationExecutionStatus): boolean {
  return status === "queued" || status === "retrying";
}

export function canRetryExecution(detail: AutomationExecutionDetail): boolean {
  return detail.status === "failed" && detail.retry_execution_id === null;
}

export function buildExecutionHistoryQuery(input: {
  automationId?: number;
  statuses: readonly AutomationExecutionStatus[];
  fromDate: string;
  throughDate: string;
  cursor?: string | null;
  limit?: number;
}): string {
  const query = new URLSearchParams();
  if (input.automationId !== undefined) query.set("automation_id", String(input.automationId));
  for (const status of input.statuses) query.append("status", status);
  if (input.fromDate) query.set("created_from", `${input.fromDate}T00:00:00.000Z`);
  if (input.throughDate) {
    const nextDay = new Date(`${input.throughDate}T00:00:00.000Z`);
    if (!Number.isNaN(nextDay.getTime())) {
      nextDay.setUTCDate(nextDay.getUTCDate() + 1);
      query.set("created_before", nextDay.toISOString());
    }
  }
  query.set("limit", String(input.limit ?? 25));
  if (input.cursor) query.set("cursor", input.cursor);
  return query.toString();
}

export function pushNextCursor(stack: readonly (string | null)[], cursor: string | null): (string | null)[] {
  return cursor ? [...stack, cursor] : [...stack];
}

export function popPreviousCursor(stack: readonly (string | null)[]): (string | null)[] {
  return stack.length > 1 ? stack.slice(0, -1) : [null];
}

export function formatExecutionDate(value: string | null): string {
  if (!value) return "Not recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short",
  }).format(date);
}

export function formatExecutionDuration(startedAt: string | null, finishedAt: string | null): string | null {
  if (!startedAt || !finishedAt) return null;
  const start = Date.parse(startedAt);
  const finish = Date.parse(finishedAt);
  if (!Number.isFinite(start) || !Number.isFinite(finish) || finish < start) return null;
  const milliseconds = finish - start;
  if (milliseconds < 1000) return `${milliseconds} ms`;
  if (milliseconds < 60_000) return `${(milliseconds / 1000).toFixed(1)} sec`;
  const minutes = Math.floor(milliseconds / 60_000);
  const seconds = Math.floor((milliseconds % 60_000) / 1000);
  return `${minutes} min ${seconds} sec`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

export function isExecutionHistory(value: unknown): value is AutomationExecutionHistory {
  if (!isRecord(value) || !Array.isArray(value.items) || !isNullableString(value.next_cursor)) return false;
  return value.items.every((item) => isRecord(item)
    && typeof item.execution_id === "string" && /^[1-9]\d{0,18}$/.test(item.execution_id)
    && Number.isSafeInteger(item.automation_id) && Number(item.automation_id) > 0
    && typeof item.status === "string" && EXECUTION_STATUSES.includes(item.status as AutomationExecutionStatus)
    && typeof item.trigger_type === "string"
    && Number.isSafeInteger(item.definition_version) && Number(item.definition_version) > 0
    && Number.isSafeInteger(item.run_sequence) && Number(item.run_sequence) > 0
    && typeof item.triggered_at === "string"
    && typeof item.created_at === "string"
    && isNullableString(item.started_at)
    && isNullableString(item.finished_at)
    && Number.isSafeInteger(item.attempt_count) && Number(item.attempt_count) >= 0
    && Number.isSafeInteger(item.max_attempts) && Number(item.max_attempts) >= 1
    && isNullableString(item.retry_of_execution_id)
    && isNullableString(item.error_category)
    && isNullableString(item.error_summary));
}

export function isExecutionDetail(value: unknown): value is AutomationExecutionDetail {
  if (!isRecord(value) || !isExecutionHistory({ items: [value], next_cursor: null })) return false;
  return typeof value.available_at === "string"
    && isNullableString(value.automation_name_snapshot)
    && (value.action_snapshot === null || (isRecord(value.action_snapshot) && Object.values(value.action_snapshot).every((item) => typeof item === "string")))
    && (value.result_summary === null || (isRecord(value.result_summary) && Object.values(value.result_summary).every((item) => typeof item === "string")))
    && isNullableString(value.retry_execution_id);
}

export function isExecutionAttempts(value: unknown): value is AutomationExecutionAttempt[] {
  return Array.isArray(value) && value.every((attempt) => isRecord(attempt)
    && typeof attempt.attempt_id === "string"
    && /^[1-9]\d{0,18}$/.test(attempt.attempt_id)
    && Number.isSafeInteger(attempt.attempt_number) && Number(attempt.attempt_number) >= 1
    && ["running", "succeeded", "retrying", "failed", "abandoned"].includes(String(attempt.status))
    && typeof attempt.started_at === "string"
    && isNullableString(attempt.finished_at)
    && isNullableString(attempt.error_category)
    && isNullableString(attempt.error_summary)
    && (attempt.result_summary === null || (isRecord(attempt.result_summary) && Object.values(attempt.result_summary).every((item) => typeof item === "string"))))
    && value.every((attempt, index) => index === 0 || Number(value[index - 1]?.attempt_number) < Number(attempt.attempt_number));
}

export function isAcceptedExecution(value: unknown): value is {
  execution_id: string;
  automation_id: number;
  status: AutomationExecutionStatus;
} {
  return isRecord(value)
    && typeof value.execution_id === "string" && /^[1-9]\d{0,18}$/.test(value.execution_id)
    && Number.isSafeInteger(value.automation_id) && Number(value.automation_id) > 0
    && typeof value.status === "string"
    && EXECUTION_STATUSES.includes(value.status as AutomationExecutionStatus)
    && typeof value.triggered_at === "string"
    && typeof value.created_at === "string"
    && typeof value.available_at === "string"
    && Number.isSafeInteger(value.definition_version)
    && Number.isSafeInteger(value.attempt_count)
    && Number.isSafeInteger(value.max_attempts);
}

export function createExecutionIdempotencyKey(): string {
  return crypto.randomUUID();
}

function browserStoredKey(storageKey?: string): string | null {
  if (!storageKey || typeof window === "undefined") return null;
  try {
    const value = window.sessionStorage.getItem(storageKey);
    return value && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
      ? value
      : null;
  } catch {
    return null;
  }
}

export function idempotencyKeyForIntent<K>(keys: Map<K, string>, intent: K, storageKey?: string): string {
  const existing = keys.get(intent);
  if (existing) return existing;
  const created = browserStoredKey(storageKey) ?? createExecutionIdempotencyKey();
  keys.set(intent, created);
  if (storageKey && typeof window !== "undefined") {
    try { window.sessionStorage.setItem(storageKey, created); } catch { /* Memory ref remains available for this view. */ }
  }
  return created;
}

export function finishIdempotencyIntent<K>(keys: Map<K, string>, intent: K, storageKey?: string): void {
  keys.delete(intent);
  if (storageKey && typeof window !== "undefined") {
    try { window.sessionStorage.removeItem(storageKey); } catch { /* Storage is optional. */ }
  }
}

export function isDefinitiveHttpFailure(error: unknown): boolean {
  return error !== null && typeof error === "object" && "status" in error
    && typeof error.status === "number" && Number.isInteger(error.status);
}

export function acquireActionLock(lock: { current: boolean }): boolean {
  if (lock.current) return false;
  lock.current = true;
  return true;
}

export function releaseActionLock(lock: { current: boolean }): void {
  lock.current = false;
}

export function isIdempotentReplayStatus(status: number): boolean {
  return status === 200;
}
