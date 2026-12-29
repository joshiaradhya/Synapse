"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  BookOpen,
  Brain,
  CheckCircle2,
  Circle,
  Compass,
  Plus,
  Sparkles,
  Target,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/features/auth/auth-context";
import { ApiClientError } from "@/lib/api-client";
import { listActivityEvents } from "@/services/activity";
import { listEntries } from "@/services/knowledge";
import { listMemories } from "@/services/memory";
import { listGoals, listTasks, patchTask } from "@/services/planning";
import type { ActivityEvent, Goal, KnowledgeEntry, Memory, Task } from "@/types/api";

interface DashboardState {
  memories: Memory[];
  tasks: Task[];
  goals: Goal[];
  entries: KnowledgeEntry[];
  activity: ActivityEvent[];
}

export function HomeDashboard() {
  const router = useRouter();
  const { user } = useAuth();
  const [data, setData] = useState<DashboardState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const greetingName = user?.email?.split("@")[0] ?? "there";

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [memories, tasks, goals, entries, activity] = await Promise.all([
          listMemories({ limit: 50, is_archived: false }),
          listTasks({ limit: 50 }),
          listGoals("active"),
          listEntries({ limit: 50 }),
          listActivityEvents({ limit: 6 }),
        ]);
        if (cancelled) return;
        setData({ memories, tasks, goals, entries, activity });
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/home");
          return;
        }
        setError(err instanceof Error ? err.message : "Could not load workspace overview.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [refreshTick, router]);

  const openTasks = data ? data.tasks.filter((t) => t.status !== "done") : [];

  async function handleToggleTask(task: Task) {
    try {
      await patchTask(task.id, { status: task.status === "done" ? "todo" : "done" });
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update task.");
    }
  }

  return (
    <div className="flex flex-col gap-7">
      <PageHeader
        title={`Welcome, ${greetingName}`}
        description="See current tasks and goals alongside recent memories, saved knowledge, and activity from your personal workspace."
        badge={
          <Badge variant="success" dot>
            Phase 3 live
          </Badge>
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <Link
              href="/ai-workspace"
              className="inline-flex h-8 items-center gap-1.5 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high"
            >
              <Sparkles className="h-3.5 w-3.5 text-primary" />
              <span>AI Workspace</span>
            </Link>
            <Link
              href="/studio"
              className="inline-flex h-8 items-center gap-1.5 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high"
            >
              <Compass className="h-3.5 w-3.5 text-secondary" />
              <span>Studio</span>
            </Link>
          </div>
        }
      />

      {error ? (
        <div role="alert" className="flex items-center justify-between gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </span>
          <Button variant="ghost" size="sm" onClick={triggerRefresh}>
            Retry
          </Button>
        </div>
      ) : null}

      {/* Overview KPIs (strictly live counts from API) */}
      <section aria-label="Workspace overview" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {loading || !data ? (
          <>
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </>
        ) : (
          <>
            <Link href="/memory">
              <Card interactive className="p-4">
                <div className="flex items-center justify-between text-on-surface-variant">
                  <span className="text-[12px] font-medium">Active memories</span>
                  <Brain className="h-4 w-4 text-primary" />
                </div>
                <p className="mt-2 font-display text-[32px] leading-none text-on-surface tabular-nums">
                  {data.memories.length}
                </p>
              </Card>
            </Link>
            <Link href="/tasks-goals">
              <Card interactive className="p-4">
                <div className="flex items-center justify-between text-on-surface-variant">
                  <span className="text-[12px] font-medium">Open tasks</span>
                  <CheckCircle2 className="h-4 w-4 text-success-tint" />
                </div>
                <p className="mt-2 font-display text-[32px] leading-none text-on-surface tabular-nums">
                  {openTasks.length}
                </p>
              </Card>
            </Link>
            <Link href="/tasks-goals">
              <Card interactive className="p-4">
                <div className="flex items-center justify-between text-on-surface-variant">
                  <span className="text-[12px] font-medium">Active goals</span>
                  <Target className="h-4 w-4 text-warning-tint" />
                </div>
                <p className="mt-2 font-display text-[32px] leading-none text-on-surface tabular-nums">
                  {data.goals.length}
                </p>
              </Card>
            </Link>
            <Link href="/knowledge">
              <Card interactive className="p-4">
                <div className="flex items-center justify-between text-on-surface-variant">
                  <span className="text-[12px] font-medium">Knowledge entries</span>
                  <BookOpen className="h-4 w-4 text-secondary" />
                </div>
                <p className="mt-2 font-display text-[32px] leading-none text-on-surface tabular-nums">
                  {data.entries.length}
                </p>
              </Card>
            </Link>
          </>
        )}
      </section>

      {/* Main 2-column grid */}
      <div className="grid gap-5 lg:grid-cols-2">
        {/* Active tasks */}
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Active tasks</CardTitle>
              <CardDescription>Mark a task complete here and its saved status updates in your workspace.</CardDescription>
            </div>
            <Link href="/tasks-goals" className="text-[12px] font-medium text-primary hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent className="space-y-2">
            {loading || !data ? (
              <Skeleton className="h-20 w-full" />
            ) : openTasks.length === 0 ? (
              <p className="text-[13px] text-on-surface-variant">
                No open tasks.{" "}
                <Link href="/tasks-goals" className="text-primary hover:underline">
                  Create a task
                </Link>
              </p>
            ) : (
              openTasks.slice(0, 5).map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2"
                >
                  <button
                    type="button"
                    onClick={() => void handleToggleTask(task)}
                    className="flex min-w-0 items-center gap-2.5 text-left"
                  >
                    <Circle className="h-4 w-4 shrink-0 text-on-surface-variant hover:text-primary" />
                    <span className="truncate text-[13px] text-on-surface">{task.title}</span>
                  </button>
                  <Badge variant={task.priority === "high" ? "error" : task.priority === "medium" ? "warning" : "default"}>
                    {task.priority}
                  </Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Active goals */}
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Goals &amp; progress</CardTitle>
              <CardDescription>Review progress on goals that are currently active.</CardDescription>
            </div>
            <Link href="/tasks-goals" className="text-[12px] font-medium text-primary hover:underline">
              Manage
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {loading || !data ? (
              <Skeleton className="h-20 w-full" />
            ) : data.goals.length === 0 ? (
              <p className="text-[13px] text-on-surface-variant">
                No active goals yet.{" "}
                <Link href="/tasks-goals" className="text-primary hover:underline">
                  Add a goal
                </Link>
              </p>
            ) : (
              data.goals.slice(0, 4).map((goal) => (
                <div key={goal.id} className="space-y-1.5">
                  <div className="flex justify-between gap-2 text-[13px]">
                    <span className="truncate font-medium text-on-surface">{goal.title}</span>
                    <span className="font-mono text-[11px] text-on-surface-variant tabular-nums">
                      {goal.progress}%
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
                    <div
                      className="h-full bg-primary-container"
                      style={{ width: `${goal.progress}%` }}
                    />
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent memories */}
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Recent memories</CardTitle>
              <CardDescription>Recently saved memories that are not archived.</CardDescription>
            </div>
            <Link href="/memory" className="text-[12px] font-medium text-primary hover:underline">
              Open Memory
            </Link>
          </CardHeader>
          <CardContent className="space-y-2">
            {loading || !data ? (
              <Skeleton className="h-20 w-full" />
            ) : data.memories.length === 0 ? (
              <p className="text-[13px] text-on-surface-variant">
                No active memories yet.{" "}
                <Link href="/memory" className="text-primary hover:underline">
                  Add one
                </Link>
              </p>
            ) : (
              data.memories.slice(0, 4).map((mem) => (
                <Link
                  key={mem.id}
                  href="/memory"
                  className="flex items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2 hover:bg-surface-high"
                >
                  <span className="truncate text-[13px] text-on-surface">{mem.title}</span>
                  <Badge variant="secondary">{mem.category}</Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent activity */}
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Recent activity</CardTitle>
              <CardDescription>A recent record of changes made across your workspace.</CardDescription>
            </div>
            <Link href="/activity" className="text-[12px] font-medium text-primary hover:underline">
              Timeline
            </Link>
          </CardHeader>
          <CardContent className="space-y-2">
            {loading || !data ? (
              <Skeleton className="h-20 w-full" />
            ) : data.activity.length === 0 ? (
              <p className="text-[13px] text-on-surface-variant">
                No activity recorded yet. Mutations across Memory, Knowledge, Tasks, and Goals will appear here.
              </p>
            ) : (
              data.activity.map((ev) => (
                <div key={ev.id} className="flex items-center justify-between gap-2 text-[13px]">
                  <span className="flex min-w-0 items-center gap-2">
                    <Activity className="h-3.5 w-3.5 shrink-0 text-on-surface-variant" />
                    <span className="truncate text-on-surface">{ev.summary}</span>
                  </span>
                  <Badge variant="default">{ev.module}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      {/* Quick actions */}
      <section aria-label="Quick actions" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Link href="/memory">
          <Card interactive className="flex items-center justify-between p-3.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              <Plus className="h-4 w-4 text-primary" /> Memory
            </span>
            <ArrowRight className="h-3.5 w-3.5 text-on-surface-variant" />
          </Card>
        </Link>
        <Link href="/knowledge">
          <Card interactive className="flex items-center justify-between p-3.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              <Plus className="h-4 w-4 text-secondary" /> Knowledge
            </span>
            <ArrowRight className="h-3.5 w-3.5 text-on-surface-variant" />
          </Card>
        </Link>
        <Link href="/ai-workspace">
          <Card interactive className="flex items-center justify-between p-3.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              <Sparkles className="h-4 w-4 text-warning-tint" /> AI Workspace
            </span>
            <Badge variant="warning">Shell</Badge>
          </Card>
        </Link>
        <Link href="/studio">
          <Card interactive className="flex items-center justify-between p-3.5">
            <span className="flex items-center gap-2 text-[13px] font-medium">
              <Compass className="h-4 w-4 text-on-surface-variant" /> Studio
            </span>
            <Badge variant="success">Live</Badge>
          </Card>
        </Link>
      </section>
    </div>
  );
}
