"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  BookOpen,
  Brain,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Compass,
  RefreshCw,
  Target,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { PageHeader } from "@/components/layout/page-header";
import { ApiClientError } from "@/lib/api-client";
import { listActivityEvents } from "@/services/activity";
import type { ActivityAction, ActivityEvent, ActivityModule } from "@/types/api";

type ModuleFilter = "all" | ActivityModule;

const PAGE_SIZE = 20;

const MODULE_TABS: readonly TabOption<ModuleFilter>[] = [
  { value: "all", label: "All" },
  { value: "memory", label: "Memory" },
  { value: "knowledge", label: "Knowledge" },
  { value: "tasks", label: "Tasks" },
  { value: "goals", label: "Goals" },
  { value: "studio", label: "Studio" },
  { value: "research", label: "Research" },
  { value: "learning", label: "Learning" },
  { value: "automations", label: "Automations" },
];

const ACTION_BADGE_VARIANT: Record<
  ActivityAction,
  "default" | "primary" | "secondary" | "success" | "warning" | "error"
> = {
  created: "success",
  completed: "primary",
  updated: "secondary",
  restored: "secondary",
  archived: "warning",
  deleted: "error",
};

function ModuleIcon({ module }: { module: ActivityModule }) {
  if (module === "memory") return <Brain className="h-4 w-4 text-primary" aria-hidden="true" />;
  if (module === "knowledge") return <BookOpen className="h-4 w-4 text-secondary" aria-hidden="true" />;
  if (module === "tasks") return <CheckSquare className="h-4 w-4 text-success-tint" aria-hidden="true" />;
  if (module === "studio") return <Compass className="h-4 w-4 text-primary" aria-hidden="true" />;
  return <Target className="h-4 w-4 text-warning-tint" aria-hidden="true" />;
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date);
}

export function ActivityWorkspace() {
  const router = useRouter();
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [moduleFilter, setModuleFilter] = useState<ModuleFilter>("all");
  const [skip, setSkip] = useState(0);
  const [refreshTick, setRefreshTick] = useState(0);

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const data = await listActivityEvents({
          skip,
          limit: PAGE_SIZE,
          module: moduleFilter === "all" ? undefined : moduleFilter,
        });
        if (cancelled) return;
        setEvents(data);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/activity");
          return;
        }
        setError(err instanceof Error ? err.message : "Could not load activity events.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [moduleFilter, skip, refreshTick, router]);

  function handleTabChange(next: ModuleFilter) {
    setModuleFilter(next);
    setSkip(0);
    setLoading(true);
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Activity"
        description="Review a time-ordered record of changes made in your workspace. The timeline helps you see what changed and when."
        badge={
          <Badge variant="success" dot>
            Live API
          </Badge>
        }
        actions={
          <Button variant="secondary" size="sm" onClick={triggerRefresh} disabled={loading}>
            <RefreshCw className={loading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
            <span>Refresh</span>
          </Button>
        }
      />

      {error ? (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2.5 text-[13px] text-error"
        >
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </span>
          <Button variant="ghost" size="sm" onClick={triggerRefresh}>
            Retry
          </Button>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          ariaLabel="Filter activity by module"
          options={MODULE_TABS}
          value={moduleFilter}
          onChange={handleTabChange}
        />
        <Badge variant="numeric">{events.length} events</Badge>
      </div>

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : events.length === 0 ? (
        <EmptyState
          icon={<Activity className="h-5 w-5" />}
          title="No activity recorded yet"
          description="Changes to memories, knowledge, tasks, and goals appear here as you create, edit, archive, restore, complete, or remove them."
        />
      ) : (
        <div className="space-y-2.5">
          {events.map((event) => (
            <Card key={event.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 items-start gap-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border border-outline-variant bg-surface-container">
                  <ModuleIcon module={event.module} />
                </span>
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-medium text-on-surface">{event.summary}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <Badge variant={ACTION_BADGE_VARIANT[event.action]}>{event.action}</Badge>
                    <span className="font-mono text-[11px] text-on-surface-variant">
                      {event.module} · {event.entity_type}
                      {event.entity_id !== null ? ` #${event.entity_id}` : ""}
                    </span>
                  </div>
                </div>
              </div>
              <time
                dateTime={event.created_at}
                className="shrink-0 font-mono text-[11px] text-on-surface-variant tabular-nums"
              >
                {formatTimestamp(event.created_at)}
              </time>
            </Card>
          ))}

          <div className="flex items-center justify-between border-t border-outline-variant pt-4">
            <span className="font-mono text-[12px] text-on-surface-variant tabular-nums">
              Offset {skip} · Page size {PAGE_SIZE}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setSkip((p) => Math.max(0, p - PAGE_SIZE));
                  setLoading(true);
                }}
                disabled={skip === 0}
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                <span>Previous</span>
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setSkip((p) => p + PAGE_SIZE);
                  setLoading(true);
                }}
                disabled={events.length < PAGE_SIZE}
              >
                <span>Next</span>
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
