import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import type { AutomationExecutionAttempt, AutomationExecutionDetail, AutomationExecutionListItem } from "@/types/api";
import { EXECUTION_STATUS_PRESENTATION, formatExecutionDate } from "./execution-ui";

export function ExecutionStatusBadge({ status }: { status: AutomationExecutionDetail["status"] }) {
  const presentation = EXECUTION_STATUS_PRESENTATION[status];
  return <Badge variant={presentation.variant} dot>{presentation.label}</Badge>;
}

export function ExecutionListCard({
  execution,
  automationName,
}: {
  execution: AutomationExecutionListItem;
  automationName?: string;
}) {
  return (
    <Card className="min-w-0">
      <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-5">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <ExecutionStatusBadge status={execution.status} />
            {execution.retry_of_execution_id ? <Badge variant="secondary">Retry</Badge> : null}
            <span className="font-mono text-[11px] text-on-surface-variant">Run #{execution.run_sequence}</span>
          </div>
          <p className="truncate text-[14px] font-medium text-on-surface">
            {automationName ?? `Automation #${execution.automation_id}`}
          </p>
          <p className="text-[12px] text-on-surface-variant">
            {execution.trigger_type} trigger · Created {formatExecutionDate(execution.created_at)}
          </p>
          {execution.started_at ? <p className="text-[12px] text-on-surface-variant">Started {formatExecutionDate(execution.started_at)}</p> : null}
          {execution.finished_at ? <p className="text-[12px] text-on-surface-variant">Finished {formatExecutionDate(execution.finished_at)}</p> : null}
          {execution.error_summary ? <p className="line-clamp-2 text-[12px] text-error">{execution.error_summary}</p> : null}
        </div>
        <Link
          href={`/automations/${execution.automation_id}/executions/${encodeURIComponent(execution.execution_id)}`}
          className="inline-flex min-h-9 shrink-0 items-center justify-center rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface hover:bg-surface-high focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          View details
        </Link>
      </CardContent>
    </Card>
  );
}

export function SafeActionSummary({ detail }: { detail: AutomationExecutionDetail }) {
  const snapshot = detail.action_snapshot;
  if (!snapshot) return <p className="text-[13px] text-on-surface-variant">Action details are unavailable.</p>;
  if (snapshot.action_type === "create_task") {
    return <div className="space-y-1 text-[13px]">
      <p className="font-medium text-on-surface">Create task</p>
      {typeof snapshot.title === "string" ? <p className="break-words text-on-surface-variant">{snapshot.title}</p> : null}
    </div>;
  }
  if (snapshot.action_type === "record_activity") {
    return <p className="text-[13px] text-on-surface-variant">Record an activity event.</p>;
  }
  return <p className="text-[13px] text-on-surface-variant">Action details are unavailable.</p>;
}

export function SafeResultSummary({ summary }: { summary: Record<string, string> | null }) {
  if (!summary) return <p className="text-[13px] text-on-surface-variant">No result summary is available.</p>;
  if (summary.action_type === "create_task" && summary.outcome === "created" && /^\d+$/.test(summary.task_id ?? "")) {
    return <p className="text-[13px] text-on-surface">Task #{summary.task_id} was created.</p>;
  }
  if (summary.action_type === "record_activity" && summary.outcome === "recorded" && /^\d+$/.test(summary.activity_id ?? "")) {
    return <p className="text-[13px] text-on-surface">Activity event #{summary.activity_id} was recorded.</p>;
  }
  return <p className="text-[13px] text-on-surface-variant">No result summary is available.</p>;
}

function AttemptStatus({ status }: { status: AutomationExecutionAttempt["status"] }) {
  const presentation = status === "succeeded"
    ? { label: "Succeeded", variant: "success" as const }
    : status === "failed"
      ? { label: "Failed", variant: "error" as const }
      : status === "abandoned"
        ? { label: "Abandoned after recovery", variant: "warning" as const }
        : status === "running"
          ? { label: "Active", variant: "primary" as const }
          : { label: "Retrying", variant: "warning" as const };
  return <Badge variant={presentation.variant} dot>{presentation.label}</Badge>;
}

export function ExecutionAttemptTimeline({ attempts }: { attempts: readonly AutomationExecutionAttempt[] }) {
  if (attempts.length === 0) {
    return <p className="rounded-sm border border-dashed border-outline-variant px-4 py-5 text-[13px] text-on-surface-variant">
      No attempts have started. Queued work appears here after a worker claims it.
    </p>;
  }
  return (
    <ol className="space-y-3" aria-label="Execution attempts in order">
      {attempts.map((attempt) => (
        <li key={attempt.attempt_id} className="relative rounded-md border border-outline-variant bg-surface-low p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[13px] font-semibold text-on-surface">Attempt {attempt.attempt_number}</h3>
            <AttemptStatus status={attempt.status} />
          </div>
          <dl className="mt-3 grid gap-2 text-[12px] sm:grid-cols-2">
            <div><dt className="text-on-surface-variant">Started</dt><dd className="text-on-surface">{formatExecutionDate(attempt.started_at)}</dd></div>
            <div><dt className="text-on-surface-variant">Finished</dt><dd className="text-on-surface">{formatExecutionDate(attempt.finished_at)}</dd></div>
          </dl>
          {attempt.error_summary ? <p className="mt-3 text-[12px] text-error">{attempt.error_category ? `${attempt.error_category}: ` : ""}{attempt.error_summary}</p> : null}
          {attempt.result_summary ? <div className="mt-3"><SafeResultSummary summary={attempt.result_summary} /></div> : null}
        </li>
      ))}
    </ol>
  );
}
