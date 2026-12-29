"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowUpRight, ListClock, Play, Plus, Trash2, Workflow } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import {
  createAutomation,
  deleteAutomation,
  enqueueAutomationExecution,
  listAutomations,
  patchAutomation,
  runAutomation,
} from "@/services/workspace-ext";
import { ApiClientError } from "@/lib/api-client";
import { acquireActionLock, finishIdempotencyIntent, idempotencyKeyForIntent, isDefinitiveHttpFailure, isIdempotentReplayStatus, releaseActionLock } from "./execution-ui";
import { useAuth } from "@/features/auth/auth-context";
import type { AutomationAction, AutomationItem, AutomationTrigger } from "@/types/api";

export function AutomationsWorkspace() {
  const router = useRouter();
  const { user } = useAuth();
  const [items, setItems] = useState<AutomationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [trigger, setTrigger] = useState<AutomationTrigger>("manual");
  const [action, setAction] = useState<AutomationAction>("create_task");
  const [actionLabel, setActionLabel] = useState("");
  const [tick, setTick] = useState(0);
  const [pending, setPending] = useState<string | null>(null);
  const pendingRef = useRef(false);
  const enqueueKeys = useRef(new Map<number, string>());

  const refresh = useCallback(() => setTick((t) => t + 1), []);
  async function runAction(key: string, action: () => Promise<unknown>, fallback: string) {
    if (!acquireActionLock(pendingRef)) return;
    setPending(key); setError(null);
    try { await action(); }
    catch (err) {
      setError(err instanceof ApiClientError ? err.message : err instanceof Error && err.name !== "TypeError" ? err.message : fallback);
    } finally { releaseActionLock(pendingRef); setPending(null); }
  }

  function queueRun(item: AutomationItem) {
    if (!item.is_enabled || item.trigger_type !== "manual" || !["create_task", "record_activity"].includes(item.action_type)) return;
    void runAction(`queue-${item.id}`, async () => {
      const storageKey = `synapse:m2f:enqueue:${user?.id ?? "unknown"}:${item.id}`;
      const key = idempotencyKeyForIntent(enqueueKeys.current, item.id, storageKey);
      try {
        const response = await enqueueAutomationExecution(item.id, key);
        finishIdempotencyIntent(enqueueKeys.current, item.id, storageKey);
        const executionId = response.data.execution_id;
        setNotice(isIdempotentReplayStatus(response.status) ? `Existing queued run found for “${item.name}”.` : `Run queued for “${item.name}”.`);
        refresh();
        router.push(`/automations/${item.id}/executions/${encodeURIComponent(executionId)}`);
      } catch (requestError) {
        // An HTTP response is definitive. A transport/shape failure is ambiguous, so keep its key for replay.
        if (isDefinitiveHttpFailure(requestError)) finishIdempotencyIntent(enqueueKeys.current, item.id, storageKey);
        throw requestError;
      }
    }, "Could not queue this automation. If the request timed out, retrying will reuse its idempotency key.");
  }

  useEffect(() => {
    let cancelled = false;
    listAutomations()
      .then((rows) => {
        if (!cancelled) setItems(rows);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load automations.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tick]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (name.trim().length < 2) return;
    await runAction("create", async () => {
      await createAutomation({
        name: name.trim(),
        trigger_type: trigger,
        action_type: action,
        action_label: actionLabel.trim() || null,
      });
      setName("");
      setActionLabel("");
      refresh();
    }, "Could not create automation.");
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Automations"
        description="Define a small set of supported actions and run the rule yourself. Scheduled triggers are not available, and automations cannot run arbitrary code."
        badge={<Badge variant="warning" dot>Manual run · No scheduler</Badge>}
        actions={<Link href="/automations/history" className="inline-flex min-h-9 items-center gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"><ListClock className="h-4 w-4" aria-hidden="true" />Execution history</Link>}
      />

      {notice ? <div role="status" className="rounded-sm border border-success-tint/30 bg-success-tint/10 px-3 py-2 text-[13px] text-success-tint">{notice}</div> : null}
      {error ? <div role="alert" className="flex items-center gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error"><AlertCircle className="h-4 w-4 shrink-0" /><span>{error}</span></div> : null}

      <form onSubmit={(e) => void handleCreate(e)} className="grid gap-2 rounded-md border border-outline-variant bg-surface-low p-3 md:grid-cols-[1fr_1fr_140px_140px_auto]">
        <Input placeholder="Automation name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
        <Input placeholder="Task title / label (optional)" value={actionLabel} onChange={(e) => setActionLabel(e.target.value)} maxLength={180} />
        <select aria-label="Trigger type" value={trigger} onChange={(e) => setTrigger(e.target.value as AutomationTrigger)} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-2 text-[12px] text-on-surface">
          <option value="manual">Manual</option>
          <option value="memory_created">On memory (planned)</option>
          <option value="task_completed">On task done (planned)</option>
          <option value="schedule_planned">Schedule (planned)</option>
        </select>
        <select aria-label="Action type" value={action} onChange={(e) => setAction(e.target.value as AutomationAction)} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-2 text-[12px] text-on-surface">
          <option value="create_task">Create task</option>
          <option value="record_activity">Log activity</option>
          <option value="notify_planned">Notify (planned)</option>
        </select>
        <Button type="submit" variant="primary" disabled={!!pending || name.trim().length < 2}>
          <Plus className="h-3.5 w-3.5" />
          <span>Add</span>
        </Button>
      </form>

      {loading ? (
        <Skeleton className="h-28 w-full" />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Workflow className="h-5 w-5" />}
          title="No automations configured"
          description="Create a rule from supported actions, such as adding a follow-up task or recording an activity event, then choose when to run it."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <Card key={item.id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <Badge variant={item.is_enabled ? "success" : "default"} dot>{item.is_enabled ? "Enabled" : "Paused"}</Badge>
                    <CardTitle className="mt-1.5">{item.name}</CardTitle>
                    <CardDescription className="font-mono text-[11px]">
                      trigger: {item.trigger_type} → action: {item.action_type}
                    </CardDescription>
                  </div>
                  <Button variant="ghost" size="icon" aria-label="Delete automation" disabled={!!pending} onClick={() => void runAction(`delete-${item.id}`, async () => { await deleteAutomation(item.id); refresh(); }, "Could not delete automation.")} className="text-on-surface-variant hover:text-error">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] text-on-surface-variant">
                  Last: {item.last_status ?? "never"}
                </span>
                <div className="flex flex-wrap gap-2">
                  <Link href={`/automations/history?automation_id=${item.id}`} className="inline-flex h-8 items-center gap-1.5 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
                    <ListClock className="h-3.5 w-3.5" aria-hidden="true" /><span>View runs</span>
                  </Link>
                  <Button variant="secondary" size="sm" disabled={!!pending} onClick={() => void runAction(`toggle-${item.id}`, async () => { await patchAutomation(item.id, { is_enabled: !item.is_enabled }); refresh(); }, "Could not update automation.")}>
                    {item.is_enabled ? "Disable" : "Enable"}
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!item.is_enabled || !!pending}
                    onClick={() => void runAction(`run-${item.id}`, async () => {
                      const res = await runAutomation(item.id);
                      if (!res || typeof res.last_status !== "string") throw new Error("Unexpected automation response.");
                      setNotice(`Automation "${res.name}" finished with status: ${res.last_status}`);
                      refresh();
                    }, "Could not run automation.")}
                  >
                    <Play className="h-3.5 w-3.5" />
                    <span>Run now</span>
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={!!pending || !item.is_enabled || item.trigger_type !== "manual" || !["create_task", "record_activity"].includes(item.action_type)}
                    title={!item.is_enabled || item.trigger_type !== "manual" || !["create_task", "record_activity"].includes(item.action_type)
                      ? "Queue run requires an enabled manual automation with an available built-in action."
                      : "Queue a durable run; this may complete after you leave the page."}
                    onClick={() => queueRun(item)}
                  >
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" /><span>{pending === `queue-${item.id}` ? "Queueing…" : "Queue run"}</span>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
