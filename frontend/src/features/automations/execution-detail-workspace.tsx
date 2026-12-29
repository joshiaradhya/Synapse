"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertCircle, ArrowLeft, RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiClientError } from "@/lib/api-client";
import { cancelAutomationExecution, getAutomationExecution, listAutomationExecutionAttempts, retryAutomationExecution } from "@/services/workspace-ext";
import type { AutomationExecutionAttempt, AutomationExecutionDetail } from "@/types/api";
import {
  canCancelExecution,
  canRetryExecution,
  acquireActionLock,
  finishIdempotencyIntent,
  formatExecutionDate,
  formatExecutionDuration,
  idempotencyKeyForIntent,
  isDefinitiveHttpFailure,
  isIdempotentReplayStatus,
  isTerminalExecution,
  canPollExecution,
  createExecutionPollGate,
  scheduleExecutionPoll,
  shouldRefreshExecutionAfterAction,
  shouldResumeExecutionPolling,
  releaseActionLock,
} from "./execution-ui";
import { ExecutionAttemptTimeline, ExecutionStatusBadge, SafeActionSummary, SafeResultSummary } from "./execution-components";
import { useAuth } from "@/features/auth/auth-context";

function requestError(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.status === 404) return "This execution is unavailable or no longer belongs to this account.";
    if (error.status === 503) return "The execution service is temporarily unavailable. Try again shortly.";
    if (error.status === 409) return "The execution changed before this action completed. Its current state has been refreshed.";
    if (error.status === 401) return "Your session has expired. Sign in again to continue.";
    if (error.status === 422) return "The request could not be validated. Refresh this page and try again.";
    return error.message;
  }
  return "The request could not be confirmed. Your current execution data is preserved; you can refresh and retry safely.";
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <Card>
    <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
    <CardContent>{children}</CardContent>
  </Card>;
}

export function ExecutionDetailWorkspace({ automationId, executionId }: { automationId: number; executionId: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const [detail, setDetail] = useState<AutomationExecutionDetail | null>(null);
  const [attempts, setAttempts] = useState<AutomationExecutionAttempt[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [pendingAction, setPendingAction] = useState<"cancel" | "retry" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reloadVersion, setReloadVersion] = useState(0);
  const retryKey = useRef<string | null>(null);
  const actionLock = useRef(false);
  const invalidRoute = !Number.isSafeInteger(automationId) || automationId <= 0 || executionId === "invalid";

  useEffect(() => {
    if (invalidRoute) return;
    let active = true;
    const pollGate = createExecutionPollGate();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | null = null;
    let latestStatus = detail?.status;

    const schedule = () => {
      if (timer) clearTimeout(timer);
      timer = undefined;
      if (!active || !canPollExecution(latestStatus, document.visibilityState)) return;
      timer = scheduleExecutionPoll((callback, delay) => setTimeout(callback, delay), () => {
        timer = undefined;
        if (canPollExecution(latestStatus, document.visibilityState)) void load();
      }, latestStatus, document.visibilityState, 5_000) ?? undefined;
    };

    const load = async (isManual = false) => {
      if (!active || !pollGate.begin(document.visibilityState, isManual)) return;
      controller = new AbortController();
      if (isManual) setRefreshing(true);
      try {
        const [nextDetail, nextAttempts] = await Promise.all([
          getAutomationExecution(automationId, executionId, controller.signal),
          listAutomationExecutionAttempts(automationId, executionId, controller.signal),
        ]);
        if (!active) return;
        setDetail(nextDetail);
        latestStatus = nextDetail.status;
        setAttempts(nextAttempts);
        setError(null);
        if (!isTerminalExecution(nextDetail.status)) schedule();
        else if (timer) clearTimeout(timer);
      } catch (requestFailure) {
        if (!active || (requestFailure instanceof DOMException && requestFailure.name === "AbortError")) return;
        setError(requestError(requestFailure));
        if (latestStatus && !isTerminalExecution(latestStatus)) schedule();
      } finally {
        pollGate.finish();
        if (active) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    };

    const onVisibilityChange = () => {
      if (shouldResumeExecutionPolling(latestStatus, document.visibilityState)) {
        if (timer) clearTimeout(timer);
        timer = undefined;
        void load();
      } else if (timer) {
        clearTimeout(timer);
        timer = undefined;
      }
    };

    void load(true);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
    // The closure intentionally restarts after explicit action refresh; polling tracks latestStatus locally.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [automationId, executionId, invalidRoute, reloadVersion]);

  async function cancel() {
    if (!detail || !canCancelExecution(detail.status) || actionLock.current) return;
    const confirmed = window.confirm("Cancel this queued execution? Cancellation only applies before a worker starts the action.");
    if (!confirmed) return;
    if (!acquireActionLock(actionLock)) return;
    setPendingAction("cancel");
    setError(null);
    setNotice(null);
    try {
      const updated = await cancelAutomationExecution(automationId, executionId);
      setDetail(updated);
      setNotice("The queued execution was cancelled.");
      setReloadVersion((version) => version + 1);
    } catch (failure) {
      setError(requestError(failure));
      if (failure instanceof ApiClientError && failure.status === 409) {
        setNotice("The worker or another request changed this execution first. Its current state is being refreshed.");
        setReloadVersion((version) => version + 1);
      }
    } finally {
      releaseActionLock(actionLock);
      setPendingAction(null);
    }
  }

  async function retry() {
    if (!detail || !canRetryExecution(detail) || !acquireActionLock(actionLock)) return;
    setPendingAction("retry");
    setError(null);
    setNotice(null);
    const storageKey = `synapse:m2f:retry:${user?.id ?? "unknown"}:${automationId}:${executionId}`;
    const retryKeys = new Map<string, string>();
    if (retryKey.current) retryKeys.set("retry", retryKey.current);
    const key = idempotencyKeyForIntent(retryKeys, "retry", storageKey);
    retryKey.current = key;
    try {
      const response = await retryAutomationExecution(automationId, executionId, key);
      finishIdempotencyIntent(retryKeys, "retry", storageKey);
      retryKey.current = null;
      const childId = response.data.execution_id;
      setNotice(isIdempotentReplayStatus(response.status) ? "The existing retry request was found." : "A retry execution was queued.");
      setReloadVersion((version) => version + 1);
      router.push(`/automations/${automationId}/executions/${encodeURIComponent(childId)}`);
    } catch (failure) {
      if (isDefinitiveHttpFailure(failure)) {
        retryKey.current = null;
        finishIdempotencyIntent(retryKeys, "retry", storageKey);
      }
      setError(requestError(failure));
      if (failure instanceof ApiClientError && shouldRefreshExecutionAfterAction(failure.status)) {
        setReloadVersion((version) => version + 1);
      }
    } finally {
      releaseActionLock(actionLock);
      setPendingAction(null);
    }
  }

  const title = detail?.automation_name_snapshot || `Execution ${executionId}`;
  if (invalidRoute) return <EmptyState title="Execution unavailable" description="This execution link is not in a valid format. Return to history and choose a run from the list." action={<Link href="/automations/history" className="text-primary underline underline-offset-4">Return to execution history</Link>} />;
  if (loading && !detail) return <div className="space-y-4" aria-label="Loading execution details"><Skeleton className="h-20 w-full" /><Skeleton className="h-48 w-full" /><Skeleton className="h-36 w-full" /></div>;
  if (!detail && error) return <EmptyState title="Execution unavailable" description={error} action={<div className="flex gap-2"><Button onClick={() => setReloadVersion((version) => version + 1)}>Retry loading</Button><Link href="/automations/history" className="inline-flex min-h-9 items-center text-[13px] text-primary underline underline-offset-4">Execution history</Link></div>} />;
  if (!detail) return <EmptyState title="Execution unavailable" description="This run may have been removed, or it may not belong to your account. Return to history to choose an available run." action={<Link href="/automations/history" className="text-primary underline underline-offset-4">Return to execution history</Link>} />;

  const duration = formatExecutionDuration(detail.started_at, detail.finished_at);
  return (
    <div className="flex flex-col gap-5" aria-busy={refreshing}>
      <PageHeader
        title={title}
        description={`Run ${detail.execution_id} · automation ${detail.automation_name_snapshot || `#${detail.automation_id}`}`}
        badge={<ExecutionStatusBadge status={detail.status} />}
        actions={<div className="flex flex-wrap gap-2">
          <Link href={`/automations/history?automation_id=${detail.automation_id}`} className="inline-flex min-h-9 items-center gap-1.5 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] text-on-surface hover:bg-surface-high focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"><ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />Automation runs</Link>
          <Button variant="secondary" size="sm" disabled={refreshing} onClick={() => setReloadVersion((version) => version + 1)}><RefreshCw className={refreshing ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} aria-hidden="true" />Refresh</Button>
        </div>}
      />

      {notice ? <p role="status" className="rounded-sm border border-primary/30 bg-primary-container/10 px-3 py-2 text-[13px] text-on-surface">{notice}</p> : null}
      {error ? <div role="alert" className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2.5 text-[13px] text-error"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" /><span>{error}</span></div> : null}
      {!isTerminalExecution(detail.status) ? <p role="status" className="text-[12px] text-on-surface-variant">This execution is active. Status refreshes every five seconds while this page is visible.</p> : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(300px,0.8fr)]">
        <div className="space-y-4">
          <Section title="Execution overview">
            <dl className="grid gap-x-4 gap-y-3 text-[12px] sm:grid-cols-2">
              <div><dt className="text-on-surface-variant">Status</dt><dd className="mt-1 text-on-surface"><ExecutionStatusBadge status={detail.status} /></dd></div>
              <div><dt className="text-on-surface-variant">Trigger</dt><dd className="mt-1 text-on-surface">{detail.trigger_type}</dd></div>
              <div><dt className="text-on-surface-variant">Execution ID</dt><dd className="mt-1 break-all font-mono text-on-surface">{detail.execution_id}</dd></div>
              <div><dt className="text-on-surface-variant">Definition version</dt><dd className="mt-1 font-mono text-on-surface">{detail.definition_version}</dd></div>
              <div><dt className="text-on-surface-variant">Run sequence</dt><dd className="mt-1 font-mono text-on-surface">{detail.run_sequence}</dd></div>
              <div><dt className="text-on-surface-variant">Attempts</dt><dd className="mt-1 font-mono text-on-surface">{detail.attempt_count} / {detail.max_attempts}</dd></div>
            </dl>
          </Section>
          <Section title="Lifecycle">
            <dl className="grid gap-x-4 gap-y-3 text-[12px] sm:grid-cols-2">
              <div><dt className="text-on-surface-variant">Created</dt><dd className="mt-1 text-on-surface">{formatExecutionDate(detail.created_at)}</dd></div>
              <div><dt className="text-on-surface-variant">Triggered</dt><dd className="mt-1 text-on-surface">{formatExecutionDate(detail.triggered_at)}</dd></div>
              <div><dt className="text-on-surface-variant">Started</dt><dd className="mt-1 text-on-surface">{formatExecutionDate(detail.started_at)}</dd></div>
              <div><dt className="text-on-surface-variant">Finished</dt><dd className="mt-1 text-on-surface">{formatExecutionDate(detail.finished_at)}</dd></div>
              {duration ? <div><dt className="text-on-surface-variant">Duration</dt><dd className="mt-1 font-mono text-on-surface">{duration}</dd></div> : null}
            </dl>
          </Section>
          <Section title="Action and result">
            <div className="space-y-4">
              <SafeActionSummary detail={detail} />
              <div className="border-t border-outline-variant pt-3"><SafeResultSummary summary={detail.result_summary} /></div>
              {detail.error_summary ? <div className="rounded-sm border border-error/30 bg-error-container/20 p-3 text-[12px] text-error"><p className="font-semibold">{detail.error_category ?? "Execution error"}</p><p className="mt-1">{detail.error_summary}</p></div> : null}
            </div>
          </Section>
        </div>

        <div className="space-y-4">
          <Section title="Attempt timeline"><ExecutionAttemptTimeline attempts={attempts} /></Section>
          <Section title="Retry lineage">
            <div className="space-y-2 text-[13px]">
              {detail.retry_of_execution_id ? <p>Retry of <Link className="font-mono text-primary underline underline-offset-2" href={`/automations/${automationId}/executions/${encodeURIComponent(detail.retry_of_execution_id)}`}>{detail.retry_of_execution_id}</Link></p> : <p className="text-on-surface-variant">This execution has no retry parent.</p>}
              {detail.retry_execution_id ? <p>Retried as <Link className="font-mono text-primary underline underline-offset-2" href={`/automations/${automationId}/executions/${encodeURIComponent(detail.retry_execution_id)}`}>{detail.retry_execution_id}</Link></p> : null}
            </div>
          </Section>
          <Section title="Available actions">
            <div className="flex flex-wrap gap-2">
              {canCancelExecution(detail.status) ? <Button variant="danger" size="sm" disabled={pendingAction !== null} onClick={() => void cancel()}>
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />{pendingAction === "cancel" ? "Cancelling…" : "Cancel execution"}
              </Button> : null}
              {canRetryExecution(detail) ? <Button variant="primary" size="sm" disabled={pendingAction !== null} onClick={() => void retry()}>
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />{pendingAction === "retry" ? "Queueing retry…" : "Retry execution"}
              </Button> : null}
              {!canCancelExecution(detail.status) && !canRetryExecution(detail) ? <p className="text-[12px] text-on-surface-variant">No actions are available for this execution state.</p> : null}
            </div>
            {canCancelExecution(detail.status) ? <p className="mt-3 text-[11px] text-on-surface-variant">Cancellation only applies before a worker starts the action.</p> : null}
            {detail.retry_execution_id ? <p className="mt-3 text-[11px] text-on-surface-variant">A retry child already exists. Only one retry can be created from this execution.</p> : null}
          </Section>
        </div>
      </div>
    </div>
  );
}
