"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiClientError } from "@/lib/api-client";
import { listAutomationExecutions, listAutomations } from "@/services/workspace-ext";
import type { AutomationExecutionHistory, AutomationExecutionStatus, AutomationItem } from "@/types/api";
import { EXECUTION_STATUSES, popPreviousCursor, pushNextCursor, restartExecutionHistory } from "./execution-ui";
import { ExecutionListCard } from "./execution-components";

const PAGE_SIZE = 25;

function statusTitle(status: AutomationExecutionStatus): string {
  return status[0]?.toUpperCase() + status.slice(1);
}

export function ExecutionHistoryWorkspace({ initialAutomationId }: { initialAutomationId?: number }) {
  const [automationIdInput, setAutomationIdInput] = useState(initialAutomationId ? String(initialAutomationId) : "");
  const [appliedAutomationId, setAppliedAutomationId] = useState<number | undefined>(initialAutomationId);
  const [selectedStatuses, setSelectedStatuses] = useState<AutomationExecutionStatus[]>([]);
  const [fromDate, setFromDate] = useState("");
  const [throughDate, setThroughDate] = useState("");
  const [appliedFilters, setAppliedFilters] = useState({ automationId: initialAutomationId as number | undefined, statuses: [] as AutomationExecutionStatus[], fromDate: "", throughDate: "" });
  const [cursorStack, setCursorStack] = useState<(string | null)[]>([null]);
  const [history, setHistory] = useState<AutomationExecutionHistory | null>(null);
  const [loadedCursor, setLoadedCursor] = useState<string | null>(null);
  const [automations, setAutomations] = useState<AutomationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const cursor = cursorStack[cursorStack.length - 1] ?? null;
  const filterStatusKey = appliedFilters.statuses.join("|");
  const filterKey = `${appliedFilters.automationId ?? ""}|${filterStatusKey}|${appliedFilters.fromDate}|${appliedFilters.throughDate}|${cursor ?? ""}`;
  const namesById = useMemo(() => new Map(automations.map((automation) => [automation.id, automation.name])), [automations]);

  const refreshFirstPage = useCallback(() => {
    const restarted = restartExecutionHistory(appliedFilters);
    setCursorStack(restarted.cursorStack);
    setAppliedFilters(restarted.filters);
    setLoading(true);
    setNotice(null);
    setError(null);
    setRefreshVersion((version) => version + 1);
  }, [appliedFilters]);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    void listAutomationExecutions({
      automationId: appliedFilters.automationId,
      statuses: appliedFilters.statuses,
      fromDate: appliedFilters.fromDate,
      throughDate: appliedFilters.throughDate,
      cursor,
      limit: PAGE_SIZE,
    }, controller.signal).then((response) => {
      if (!cancelled) {
        setHistory(response);
        setLoadedCursor(cursor);
      }
    }).catch((requestError: unknown) => {
      if (cancelled || (requestError instanceof DOMException && requestError.name === "AbortError")) return;
      if (requestError instanceof ApiClientError && requestError.status === 422 && cursor) {
        setError("This history page is no longer valid. Restart from the newest executions.");
      } else if (requestError instanceof ApiClientError && requestError.status === 401) {
        setError("Your session has expired. Sign in again to view execution history.");
      } else {
        setError(requestError instanceof Error ? requestError.message : "Could not load execution history.");
      }
    }).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [appliedFilters.automationId, appliedFilters.statuses, filterStatusKey, appliedFilters.fromDate, appliedFilters.throughDate, cursor, filterKey, refreshVersion]);

  useEffect(() => {
    let cancelled = false;
    void listAutomations(0, 100).then((rows) => {
      if (!cancelled) setAutomations(rows);
    }).catch(() => {
      // History remains useful with stable automation IDs if definitions cannot load.
    });
    return () => { cancelled = true; };
  }, []);

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsedId = automationIdInput.trim() ? Number(automationIdInput) : undefined;
    if (parsedId !== undefined && (!Number.isSafeInteger(parsedId) || parsedId < 1)) {
      setError("Enter a valid positive automation ID, or leave the field empty.");
      return;
    }
    if (fromDate && throughDate && fromDate > throughDate) {
      setError("The start date must be on or before the end date.");
      return;
    }
    setError(null);
    setNotice(null);
    setLoading(true);
    setHistory(null);
    setAppliedAutomationId(parsedId);
    setAppliedFilters({ automationId: parsedId, statuses: [...selectedStatuses], fromDate, throughDate });
    setCursorStack([null]);
  }

  function clearFilters() {
    setAutomationIdInput("");
    setAppliedAutomationId(undefined);
    setSelectedStatuses([]);
    setFromDate("");
    setThroughDate("");
    setAppliedFilters({ automationId: undefined, statuses: [], fromDate: "", throughDate: "" });
    setCursorStack([null]);
    setLoading(true);
    setHistory(null);
    setError(null);
    setNotice(null);
  }

  function toggleStatus(status: AutomationExecutionStatus) {
    setSelectedStatuses((current) => current.includes(status)
      ? current.filter((item) => item !== status)
      : [...current, status]);
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={appliedAutomationId ? "Automation runs" : "Execution history"}
        description={appliedAutomationId
          ? `Review the recorded runs and outcomes for automation #${appliedAutomationId}.`
          : "Review automation runs, their outcomes, and any retry attempts recorded by the worker."}
        badge={<Badge variant="secondary">User-scoped history</Badge>}
        actions={<Button variant="secondary" size="sm" onClick={refreshFirstPage} disabled={loading}>
          <RefreshCw className={loading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} aria-hidden="true" />
          <span>Refresh</span>
        </Button>}
      />

      {notice ? <p role="status" className="rounded-sm border border-primary/30 bg-primary-container/10 px-3 py-2 text-[13px] text-on-surface">{notice}</p> : null}
      {error ? <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2.5 text-[13px] text-error">
        <span className="flex items-center gap-2"><AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />{error}</span>
        <div className="flex gap-2">
          {error.includes("Sign in") ? <Link className="underline underline-offset-2" href="/login">Sign in</Link> : null}
          <Button variant="ghost" size="sm" onClick={refreshFirstPage}>Restart from newest</Button>
        </div>
      </div> : null}

      <form onSubmit={applyFilters} className="grid gap-4 rounded-md border border-outline-variant bg-surface-low p-4 lg:grid-cols-[minmax(150px,1fr)_minmax(150px,1fr)_minmax(150px,1fr)_minmax(150px,1fr)_auto]">
        <label className="flex flex-col gap-1.5 text-[12px] font-medium text-on-surface">
          Automation ID
          <input type="number" min="1" inputMode="numeric" list="automation-filter-options" value={automationIdInput} onChange={(event) => setAutomationIdInput(event.target.value)} placeholder="All automations" className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] font-normal text-on-surface focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" />
          <datalist id="automation-filter-options">{automations.map((automation) => <option key={automation.id} value={automation.id}>{automation.name}</option>)}</datalist>
        </label>
        <label className="flex flex-col gap-1.5 text-[12px] font-medium text-on-surface">
          Created from
          <input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] font-normal text-on-surface focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" />
        </label>
        <label className="flex flex-col gap-1.5 text-[12px] font-medium text-on-surface">
          Created through
          <input type="date" value={throughDate} onChange={(event) => setThroughDate(event.target.value)} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] font-normal text-on-surface focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" />
        </label>
        <fieldset className="min-w-0">
          <legend className="mb-1.5 text-[12px] font-medium text-on-surface">Status</legend>
          <div className="flex flex-wrap gap-x-3 gap-y-1.5">
            {EXECUTION_STATUSES.map((status) => <label key={status} className="inline-flex items-center gap-1.5 text-[12px] text-on-surface-variant">
              <input type="checkbox" checked={selectedStatuses.includes(status)} onChange={() => toggleStatus(status)} className="accent-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary" />
              {statusTitle(status)}
            </label>)}
          </div>
        </fieldset>
        <div className="flex items-end gap-2">
          <Button type="submit" variant="primary" size="sm">Apply</Button>
          <Button type="button" variant="ghost" size="sm" onClick={clearFilters}>Clear</Button>
        </div>
      </form>

      {loading && !history ? <div className="space-y-3" aria-label="Loading execution history"><Skeleton className="h-28 w-full" /><Skeleton className="h-28 w-full" /><Skeleton className="h-28 w-full" /></div> : null}
      {!loading && history && history.items.length === 0 ? <EmptyState
        title="No executions found"
        description={appliedAutomationId ? "No runs for this automation match the selected filters. Try changing the filters or clearing them." : "No automation runs match the selected filters yet. Runs appear here after an automation is accepted for background processing."}
        action={<Link href="/automations" className="text-[13px] font-medium text-primary underline underline-offset-4">Open automations</Link>}
      /> : null}
      {history && history.items.length > 0 ? <div className="space-y-3" aria-busy={loading}>
        {loading ? <p role="status" className="text-[12px] text-on-surface-variant">Updating history…</p> : null}
        {history.items.map((execution) => <ExecutionListCard
          key={execution.execution_id}
          execution={execution}
          automationName={namesById.get(execution.automation_id)}
        />)}
        <div className="flex flex-col gap-3 border-t border-outline-variant pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="font-mono text-[11px] text-on-surface-variant">Page {Math.max(0, cursorStack.indexOf(loadedCursor)) + 1} · {history.items.length} executions</p>
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" disabled={loading || cursorStack.length <= 1} onClick={() => { setError(null); setLoading(true); setCursorStack((stack) => popPreviousCursor(stack)); }}>Previous</Button>
            <Button variant="secondary" size="sm" disabled={loading || !history.next_cursor} onClick={() => { setError(null); setLoading(true); setCursorStack((stack) => pushNextCursor(stack, history.next_cursor)); }}>Next</Button>
          </div>
        </div>
      </div> : null}
      {loading && history?.items.length === 0 ? <Skeleton className="h-28 w-full" /> : null}
    </div>
  );
}
