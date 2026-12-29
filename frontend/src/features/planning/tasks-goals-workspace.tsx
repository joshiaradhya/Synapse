"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Circle,
  Kanban,
  List,
  Plus,
  RefreshCw,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, type TabOption } from "@/components/ui/tabs";
import { PageHeader } from "@/components/layout/page-header";
import { ApiClientError } from "@/lib/api-client";
import {
  createGoal,
  createTask,
  deleteGoal,
  deleteTask,
  listGoals,
  listTasks,
  patchGoal,
  patchTask,
} from "@/services/planning";
import type { Goal, GoalStatus, Task, TaskPriority, TaskStatus } from "@/types/api";

type MainTab = "tasks" | "goals";
type TaskView = "kanban" | "list";

const MAIN_TABS: readonly TabOption<MainTab>[] = [
  { value: "tasks", label: "Tasks" },
  { value: "goals", label: "Goals" },
];

const TASK_COLUMNS: readonly { status: TaskStatus; label: string }[] = [
  { status: "todo", label: "To do" },
  { status: "in_progress", label: "In progress" },
  { status: "review", label: "Review" },
  { status: "done", label: "Done" },
];

const PRIORITY_BADGE: Record<TaskPriority, "default" | "warning" | "error"> = {
  low: "default",
  medium: "warning",
  high: "error",
};

function TaskModal({
  goals,
  onClose,
  onSave,
}: {
  goals: Goal[];
  onClose: () => void;
  onSave: (payload: {
    title: string;
    description: string | null;
    status: TaskStatus;
    priority: TaskPriority;
    due_date: string | null;
    goal_id: number | null;
  }) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<TaskStatus>("todo");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [dueDate, setDueDate] = useState("");
  const [goalId, setGoalId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (title.trim().length < 3 || title.trim().length > 140) {
      setError("Title must be 3–140 characters.");
      return;
    }
    setSubmitting(true);
    try {
      await onSave({
        title: title.trim(),
        description: description.trim() || null,
        status,
        priority,
        due_date: dueDate || null,
        goal_id: goalId ? Number.parseInt(goalId, 10) : null,
      });
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create task.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <button type="button" aria-label="Close modal" onClick={onClose} className="fixed inset-0 bg-black/65" />
      <div className="relative z-10 w-full max-w-lg rounded-md border border-outline-variant bg-surface-low p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-[26px] font-normal text-on-surface">New task</h2>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3.5" noValidate>
          {error ? (
            <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
              {error}
            </div>
          ) : null}

          <Input label="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={140} required />

          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] font-medium text-on-surface">Description</span>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
            />
          </label>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5">
              <span className="text-[12px] font-medium text-on-surface">Status</span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as TaskStatus)}
                className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface"
              >
                {TASK_COLUMNS.map((c) => (
                  <option key={c.status} value={c.status}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[12px] font-medium text-on-surface">Priority</span>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
                className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Due date" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
            <label className="flex flex-col gap-1.5">
              <span className="text-[12px] font-medium text-on-surface">Linked goal</span>
              <select
                value={goalId}
                onChange={(e) => setGoalId(e.target.value)}
                className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface"
              >
                <option value="">None</option>
                {goals.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.title}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex justify-end gap-2 border-t border-outline-variant pt-4">
            <Button variant="ghost" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Creating…" : "Create task"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

function GoalModal({
  onClose,
  onSave,
}: {
  onClose: () => void;
  onSave: (payload: {
    title: string;
    description: string | null;
    target_date: string | null;
    progress: number;
  }) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (title.trim().length < 3 || title.trim().length > 120) {
      setError("Title must be 3–120 characters.");
      return;
    }
    setSubmitting(true);
    try {
      await onSave({
        title: title.trim(),
        description: description.trim() || null,
        target_date: targetDate || null,
        progress,
      });
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create goal.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <button type="button" aria-label="Close modal" onClick={onClose} className="fixed inset-0 bg-black/65" />
      <div className="relative z-10 w-full max-w-lg rounded-md border border-outline-variant bg-surface-low p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-[26px] font-normal text-on-surface">New goal</h2>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3.5" noValidate>
          {error ? (
            <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
              {error}
            </div>
          ) : null}

          <Input label="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} required />

          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] font-medium text-on-surface">Description</span>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface focus:border-primary focus:outline-none"
            />
          </label>

          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Target date" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} />
            <label className="flex flex-col gap-1.5">
              <span className="flex justify-between text-[12px] font-medium text-on-surface">
                <span>Initial progress</span>
                <span className="font-mono tabular-nums">{progress}%</span>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={progress}
                onChange={(e) => setProgress(Number(e.target.value))}
                className="mt-2 accent-primary-container"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2 border-t border-outline-variant pt-4">
            <Button variant="ghost" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Creating…" : "Create goal"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function TasksGoalsWorkspace() {
  const router = useRouter();
  const [mainTab, setMainTab] = useState<MainTab>("tasks");
  const [taskView, setTaskView] = useState<TaskView>("kanban");
  const [priorityFilter, setPriorityFilter] = useState<"all" | TaskPriority>("all");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [taskModalOpen, setTaskModalOpen] = useState(false);
  const [goalModalOpen, setGoalModalOpen] = useState(false);

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [taskRows, goalRows] = await Promise.all([
          listTasks({
            limit: 100,
            priority: priorityFilter === "all" ? undefined : priorityFilter,
          }),
          listGoals(),
        ]);
        if (cancelled) return;
        setTasks(taskRows);
        setGoals(goalRows);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/tasks-goals");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load tasks and goals.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [priorityFilter, refreshTick, router]);

  async function handleTaskStatusChange(task: Task, status: TaskStatus) {
    try {
      await patchTask(task.id, { status });
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update task.");
    }
  }

  async function handleDeleteTask(id: number) {
    if (!window.confirm("Delete this task?")) return;
    try {
      await deleteTask(id);
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete task.");
    }
  }

  async function handleUpdateGoal(goal: Goal, patch: { progress?: number; status?: GoalStatus }) {
    try {
      await patchGoal(goal.id, patch);
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update goal.");
    }
  }

  async function handleDeleteGoal(id: number) {
    if (!window.confirm("Delete this goal? Linked tasks will remain unlinked.")) return;
    try {
      await deleteGoal(id);
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete goal.");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Tasks & Goals"
        description="Turn plans into tasks with priorities and due dates, then use goals to track progress toward larger outcomes."
        badge={
          <Badge variant="success" dot>
            Live API
          </Badge>
        }
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={triggerRefresh} disabled={loading}>
              <RefreshCw className={loading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
              <span>Refresh</span>
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setGoalModalOpen(true)}>
              <Target className="h-3.5 w-3.5" />
              <span>New goal</span>
            </Button>
            <Button variant="primary" size="sm" onClick={() => setTaskModalOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              <span>New task</span>
            </Button>
          </>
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

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs ariaLabel="Tasks and Goals sections" options={MAIN_TABS} value={mainTab} onChange={setMainTab} />

        {mainTab === "tasks" ? (
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by priority"
              value={priorityFilter}
              onChange={(e) => {
                setPriorityFilter(e.target.value as "all" | TaskPriority);
                setLoading(true);
              }}
              className="h-8 rounded-sm border border-outline-variant bg-surface-low px-2.5 text-[12px] text-on-surface"
            >
              <option value="all">All priorities</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <div className="inline-flex rounded-sm border border-outline-variant bg-surface-low p-0.5">
              <button
                type="button"
                onClick={() => setTaskView("kanban")}
                aria-label="Kanban view"
                className={
                  taskView === "kanban"
                    ? "rounded-sm bg-surface-high p-1.5 text-on-surface"
                    : "rounded-sm p-1.5 text-on-surface-variant hover:text-on-surface"
                }
              >
                <Kanban className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setTaskView("list")}
                aria-label="List view"
                className={
                  taskView === "list"
                    ? "rounded-sm bg-surface-high p-1.5 text-on-surface"
                    : "rounded-sm p-1.5 text-on-surface-variant hover:text-on-surface"
                }
              >
                <List className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-3">
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : mainTab === "tasks" ? (
        tasks.length === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="h-5 w-5" />}
            title="No tasks yet"
            description="Add a clear next action, set its priority or due date, and optionally connect it to a goal."
            action={
              <Button variant="primary" size="sm" onClick={() => setTaskModalOpen(true)}>
                <Plus className="h-3.5 w-3.5" />
                <span>Create first task</span>
              </Button>
            }
          />
        ) : taskView === "kanban" ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {TASK_COLUMNS.map((col) => {
              const columnTasks = tasks.filter((t) => t.status === col.status);
              return (
                <section key={col.status} className="flex flex-col gap-2.5 rounded-md border border-outline-variant bg-surface-low/60 p-3">
                  <div className="flex items-center justify-between px-1">
                    <h3 className="text-[13px] font-semibold text-on-surface">{col.label}</h3>
                    <Badge variant="numeric">{columnTasks.length}</Badge>
                  </div>
                  <div className="space-y-2.5">
                    {columnTasks.map((task) => {
                      const linkedGoal = goals.find((g) => g.id === task.goal_id);
                      return (
                        <Card key={task.id} className="p-3.5">
                          <div className="flex items-start justify-between gap-2">
                            <p className={task.status === "done" ? "text-[13px] font-medium text-on-surface-variant line-through" : "text-[13px] font-medium text-on-surface"}>
                              {task.title}
                            </p>
                            <button
                              type="button"
                              onClick={() => void handleDeleteTask(task.id)}
                              aria-label={`Delete task ${task.title}`}
                              className="shrink-0 rounded-sm p-1 text-on-surface-variant hover:bg-error-container/30 hover:text-error"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                          {task.description ? (
                            <p className="mt-1 line-clamp-2 text-[12px] text-on-surface-variant">
                              {task.description}
                            </p>
                          ) : null}
                          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                            <Badge variant={PRIORITY_BADGE[task.priority]}>{task.priority}</Badge>
                            {task.due_date ? (
                              <span className="inline-flex items-center gap-1 font-mono text-[10px] text-on-surface-variant tabular-nums">
                                <Calendar className="h-3 w-3" />
                                {task.due_date}
                              </span>
                            ) : null}
                          </div>
                          {linkedGoal ? (
                            <p className="mt-2 truncate font-mono text-[10px] text-secondary">
                              Goal: {linkedGoal.title}
                            </p>
                          ) : null}
                          <div className="mt-2.5 border-t border-outline-variant pt-2">
                            <select
                              aria-label={`Change status for ${task.title}`}
                              value={task.status}
                              onChange={(e) => void handleTaskStatusChange(task, e.target.value as TaskStatus)}
                              className="h-7 w-full rounded-sm border border-outline-variant bg-surface-lowest px-2 text-[11px] text-on-surface"
                            >
                              {TASK_COLUMNS.map((opt) => (
                                <option key={opt.status} value={opt.status}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        </Card>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>
        ) : (
          <div className="space-y-2">
            {tasks.map((task) => {
              const isDone = task.status === "done";
              return (
                <Card key={task.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                  <div className="flex min-w-0 items-center gap-3">
                    <button
                      type="button"
                      onClick={() => void handleTaskStatusChange(task, isDone ? "todo" : "done")}
                      aria-label={isDone ? `Mark ${task.title} incomplete` : `Complete ${task.title}`}
                      className="text-on-surface-variant hover:text-primary"
                    >
                      {isDone ? (
                        <CheckCircle2 className="h-4 w-4 text-success-tint" />
                      ) : (
                        <Circle className="h-4 w-4" />
                      )}
                    </button>
                    <div className="min-w-0">
                      <p className={isDone ? "truncate text-[13px] text-on-surface-variant line-through" : "truncate text-[13px] font-medium text-on-surface"}>
                        {task.title}
                      </p>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2">
                        <Badge variant={PRIORITY_BADGE[task.priority]}>{task.priority}</Badge>
                        <Badge variant="default">{task.status.replace("_", " ")}</Badge>
                        {task.due_date ? (
                          <span className="font-mono text-[11px] text-on-surface-variant tabular-nums">
                            Due {task.due_date}
                          </span>
                        ) : null}
                      </div>
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => void handleDeleteTask(task.id)}
                    aria-label={`Delete task ${task.title}`}
                    className="text-on-surface-variant hover:text-error"
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </Card>
              );
            })}
          </div>
        )
      ) : goals.length === 0 ? (
        <EmptyState
          icon={<Target className="h-5 w-5" />}
          title="No goals yet"
          description="Describe an outcome you want to reach, then link related tasks to see how your work contributes."
          action={
            <Button variant="primary" size="sm" onClick={() => setGoalModalOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              <span>Create first goal</span>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {goals.map((goal) => {
            const linkedCount = tasks.filter((t) => t.goal_id === goal.id).length;
            return (
              <Card key={goal.id}>
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <Badge variant={goal.status === "completed" ? "success" : goal.status === "paused" ? "warning" : "primary"} dot>
                        {goal.status}
                      </Badge>
                      <CardTitle className="pt-1 font-display text-[22px] font-normal">
                        {goal.title}
                      </CardTitle>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => void handleDeleteGoal(goal.id)}
                      aria-label={`Delete goal ${goal.title}`}
                      className="text-on-surface-variant hover:text-error"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                  {goal.description ? <CardDescription>{goal.description}</CardDescription> : null}
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="space-y-1.5">
                    <div className="flex justify-between font-mono text-[11px] text-on-surface-variant tabular-nums">
                      <span>Progress</span>
                      <span>{goal.progress}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-container">
                      <div
                        className="h-full bg-primary-container transition-[width] duration-150"
                        style={{ width: `${goal.progress}%` }}
                      />
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <span className="font-mono text-[11px] text-on-surface-variant tabular-nums">
                      {linkedCount} linked task{linkedCount === 1 ? "" : "s"}
                      {goal.target_date ? ` · Target ${goal.target_date}` : ""}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          const next = Math.min(100, goal.progress + 10);
                          void handleUpdateGoal(goal, {
                            progress: next,
                            status: next === 100 ? "completed" : goal.status,
                          });
                        }}
                        disabled={goal.progress >= 100}
                      >
                        +10%
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {taskModalOpen ? (
        <TaskModal
          goals={goals}
          onClose={() => setTaskModalOpen(false)}
          onSave={async (payload) => {
            await createTask(payload);
            triggerRefresh();
          }}
        />
      ) : null}
      {goalModalOpen ? (
        <GoalModal
          onClose={() => setGoalModalOpen(false)}
          onSave={async (payload) => {
            await createGoal(payload);
            triggerRefresh();
          }}
        />
      ) : null}
    </div>
  );
}
