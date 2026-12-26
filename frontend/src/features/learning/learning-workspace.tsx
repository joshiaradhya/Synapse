"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, Circle, GraduationCap, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import {
  addLearningLesson,
  createLearningPath,
  deleteLearningLesson,
  deleteLearningPath,
  listLearningPaths,
  patchLearningLesson,
} from "@/services/workspace-ext";
import type { LearningPath } from "@/types/api";

export function LearningWorkspace() {
  const [paths, setPaths] = useState<LearningPath[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [lessonDrafts, setLessonDrafts] = useState<Record<number, string>>({});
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
    async function load() {
      try {
        const rows = await listLearningPaths();
        if (!cancelled) {
          setPaths(rows);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load learning paths.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [tick]);

  async function handleCreatePath(e: FormEvent) {
    e.preventDefault();
    if (title.trim().length < 3) return;
    await runAction("create-path", async () => {
      const created = await createLearningPath({ title: title.trim(), topic: topic.trim() || null });
      if (!created || !Array.isArray(created.lessons)) throw new Error("Unexpected learning path response.");
      setTitle("");
      setTopic("");
      refresh();
    }, "Could not create learning path.");
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Learning"
        description="Structured learning paths, lessons, and study progress. AI-generated recommendations are not connected."
        badge={<Badge variant="success" dot>Live API</Badge>}
      />

      {error ? (
        <div role="alert" className="flex items-center gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <form onSubmit={(e) => void handleCreatePath(e)} className="grid gap-2 rounded-md border border-outline-variant bg-surface-low p-3 sm:grid-cols-[1fr_200px_auto]">
        <Input placeholder="New learning path (e.g. Distributed Systems)" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={140} />
        <Input placeholder="Topic (optional)" value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={80} />
        <Button type="submit" variant="primary" disabled={!!pending || title.trim().length < 3}>
          <Plus className="h-3.5 w-3.5" />
          <span>Create path</span>
        </Button>
      </form>

      {loading ? (
        <Skeleton className="h-36 w-full" />
      ) : paths.length === 0 ? (
        <EmptyState
          icon={<GraduationCap className="h-5 w-5" />}
          title="No learning paths yet"
          description="Create a path and break it into lessons you can check off as you study."
        />
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {paths.map((p) => {
            const doneCount = p.lessons.filter((l) => l.is_completed).length;
            const pct = p.lessons.length > 0 ? Math.round((doneCount / p.lessons.length) * 100) : 0;
            const minutes = p.lessons.reduce((sum, l) => sum + l.study_minutes, 0);
            return (
              <Card key={p.id}>
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant="primary">{p.status}</Badge>
                        {p.topic ? <Badge variant="secondary">{p.topic}</Badge> : null}
                      </div>
                      <CardTitle className="mt-2 font-display text-[24px] font-normal">{p.title}</CardTitle>
                      <CardDescription className="font-mono text-[11px] tabular-nums">
                        {doneCount}/{p.lessons.length} lessons · {pct}% · {minutes} min logged
                      </CardDescription>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${p.title}`}
                      onClick={() => void runAction(`delete-path-${p.id}`, async () => {
                        if (!window.confirm("Delete this learning path?")) return;
                        await deleteLearningPath(p.id);
                        refresh();
                      }, "Could not delete learning path.")}
                      className="text-on-surface-variant hover:text-error"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
                    <div className="h-full bg-primary-container transition-[width] duration-150" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="space-y-1.5">
                    {p.lessons.map((l) => (
                      <div key={l.id} className="flex items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2">
                        <button
                          type="button"
                          disabled={!!pending}
                          onClick={() => void runAction(`toggle-${l.id}`, async () => {
                            const updated = await patchLearningLesson(p.id, l.id, { is_completed: !l.is_completed });
                            if (!updated || typeof updated.is_completed !== "boolean") throw new Error("Unexpected lesson response.");
                            setPaths((prev) => prev.map((path) => path.id === p.id ? { ...path, lessons: path.lessons.map((lesson) => lesson.id === l.id ? updated : lesson) } : path));
                          }, "Could not update lesson.")}
                          className="flex min-w-0 items-center gap-2 text-left"
                        >
                          {l.is_completed ? <CheckCircle2 className="h-4 w-4 shrink-0 text-success-tint" /> : <Circle className="h-4 w-4 shrink-0 text-on-surface-variant" />}
                          <span className={l.is_completed ? "truncate text-[13px] text-on-surface-variant line-through" : "truncate text-[13px] text-on-surface"}>
                            {l.title}
                          </span>
                        </button>
                        <Button variant="ghost" size="icon" aria-label="Delete lesson" disabled={!!pending} onClick={() => void runAction(`delete-lesson-${l.id}`, async () => { await deleteLearningLesson(p.id, l.id); refresh(); }, "Could not delete lesson.")} className="text-on-surface-variant hover:text-error">
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    ))}
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const val = (lessonDrafts[p.id] ?? "").trim();
                      if (val.length < 2) return;
                      void runAction(`add-lesson-${p.id}`, async () => {
                        const lesson = await addLearningLesson(p.id, { title: val });
                        if (!lesson || typeof lesson.id !== "number") throw new Error("Unexpected lesson response.");
                        setLessonDrafts((prev) => ({ ...prev, [p.id]: "" })); refresh();
                      }, "Could not add lesson.");
                    }}
                    className="flex gap-2 pt-1"
                  >
                    <Input
                      placeholder="Add lesson…"
                      value={lessonDrafts[p.id] ?? ""}
                      onChange={(e) => setLessonDrafts((prev) => ({ ...prev, [p.id]: e.target.value }))}
                    />
                    <Button type="submit" variant="secondary" size="sm" disabled={!!pending || (lessonDrafts[p.id] ?? "").trim().length < 2}>Add</Button>
                  </form>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
