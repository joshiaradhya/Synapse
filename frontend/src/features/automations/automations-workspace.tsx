"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Play, Plus, Trash2, Workflow } from "lucide-react";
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
  listAutomations,
  patchAutomation,
  runAutomation,
} from "@/services/workspace-ext";
import type { AutomationAction, AutomationItem, AutomationTrigger } from "@/types/api";

export function AutomationsWorkspace() {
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

  const refresh = useCallback(() => setTick((t) => t + 1), []);
  async function runAction(key: string, action: () => Promise<unknown>, fallback: string) {
    if (pending) return;
    setPending(key); setError(null);
    try { await action(); }
    catch (err) { setError(err instanceof Error ? err.message : fallback); }
    finally { setPending(null); }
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
        description="Declarative workflow rules runnable manually. Background cron scheduling is not active yet — no arbitrary code is executed."
        badge={<Badge variant="warning" dot>Manual run · No scheduler</Badge>}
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
          description="Define safe declarative rules (such as creating a follow-up task or logging an activity event) and run them manually."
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
                <div className="flex gap-2">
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
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
