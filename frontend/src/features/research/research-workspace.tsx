"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertCircle, ExternalLink, Microscope, Plus, Search, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import {
  addResearchSource,
  createResearchProject,
  deleteResearchProject,
  deleteResearchSource,
  getResearchProject,
  listResearchProjects,
  patchResearchProject,
} from "@/services/workspace-ext";
import type { ResearchProjectDetail, ResearchProjectSummary, ResearchSourceType } from "@/types/api";
import { isSafeResearchUrl } from "@/lib/research-url";

export function ResearchWorkspace() {
  const [projects, setProjects] = useState<ResearchProjectSummary[]>([]);
  const [active, setActive] = useState<ResearchProjectDetail | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newTitle, setNewTitle] = useState("");
  const [newQuestion, setNewQuestion] = useState("");
  const [srcTitle, setSrcTitle] = useState("");
  const [srcUrl, setSrcUrl] = useState("");
  const [srcType, setSrcType] = useState<ResearchSourceType>("paper");
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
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
        const list = await listResearchProjects(query);
        if (cancelled) return;
        setProjects(list);
        if (list[0]) {
          let detail: ResearchProjectDetail;
          try { detail = await getResearchProject(active?.id ?? list[0].id); }
          catch { detail = await getResearchProject(list[0].id); }
          if (!detail || !Array.isArray(detail.sources)) throw new Error("Unexpected research project response.");
          if (!cancelled) setActive(detail);
        } else {
          setActive(null);
        }
        setError(null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load research projects.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick]);

  async function handleCreateProject(e: FormEvent) {
    e.preventDefault();
    if (newTitle.trim().length < 3) return;
    try {
      await runAction("create-project", async () => { const created = await createResearchProject({
        title: newTitle.trim(),
        question: newQuestion.trim() || null,
      });
      if (!created || !Array.isArray(created.sources)) throw new Error("Unexpected project response.");
      setNewTitle("");
      setNewQuestion("");
      setProjects((prev) => [created, ...prev]);
      setActive(created);
      }, "Could not create project.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not create project."); }
  }

  async function handleAddSource(e: FormEvent) {
    e.preventDefault();
    if (!active || srcTitle.trim().length < 2) return;
    if (!isSafeResearchUrl(srcUrl)) { setError("Source URL must be a valid HTTPS URL."); return; }
    if (busy || pending) return;
    setBusy(true);
    try {
      const src = await addResearchSource(active.id, {
        title: srcTitle.trim(),
        url: srcUrl.trim() || null,
        source_type: srcType,
      });
      setSrcTitle("");
      setSrcUrl("");
      setActive({ ...active, sources: [...active.sources, src] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add source.");
    } finally { setBusy(false); }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Research"
        description="Keep research questions, project progress, and cited source links together. Automatic paper search and scholarly database connections are not available yet."
        badge={<Badge variant="success" dot>Live API</Badge>}
      />

      {error ? (
        <div role="alert" className="flex items-center gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
        <div className="space-y-4">
          <form onSubmit={(e) => void handleCreateProject(e)} className="space-y-2 rounded-md border border-outline-variant bg-surface-low p-3">
            <Input placeholder="New research project…" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} maxLength={140} />
            <Input placeholder="Core question (optional)" value={newQuestion} onChange={(e) => setNewQuestion(e.target.value)} maxLength={500} />
    <Button type="submit" variant="primary" size="sm" className="w-full" disabled={!!pending || newTitle.trim().length < 3}>
              <Plus className="h-3.5 w-3.5" />
              <span>Create project</span>
            </Button>
          </form>

          <form onSubmit={(e) => { e.preventDefault(); refresh(); }} className="flex gap-2">
            <Input placeholder="Search projects…" leftIcon={<Search className="h-3.5 w-3.5" />} value={query} onChange={(e) => setQuery(e.target.value)} />
            <Button type="submit" variant="secondary" size="sm">Go</Button>
          </form>

          {loading ? (
            <Skeleton className="h-28 w-full" />
          ) : (
            <div className="space-y-1.5">
              {projects.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  disabled={!!pending}
                  onClick={() => void runAction(`select-${p.id}`, async () => {
                    const detail = await getResearchProject(p.id);
                    if (!detail || !Array.isArray(detail.sources)) throw new Error("Unexpected research project response.");
                    setActive(detail);
                  }, "Could not open research project.")}
                  className={
                    active?.id === p.id
                      ? "w-full rounded-sm border border-primary/50 bg-surface-high p-3 text-left"
                      : "w-full rounded-sm border border-outline-variant bg-surface-low p-3 text-left hover:bg-surface-container"
                  }
                >
                  <p className="truncate text-[13px] font-medium text-on-surface">{p.title}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-on-surface-variant">{p.status} · {p.progress}%</p>
                </button>
              ))}
            </div>
          )}
        </div>

        <div>
          {!active ? (
            <EmptyState
              icon={<Microscope className="h-5 w-5" />}
              title="No research project selected"
              description="Create a project to keep its research question, progress, and cited source links together in your account."
            />
          ) : (
            <Card elevated>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <Badge variant="primary">{active.status}</Badge>
                    <CardTitle className="mt-2 font-display text-[26px] font-normal">{active.title}</CardTitle>
                    {active.question ? <CardDescription className="mt-1">{active.question}</CardDescription> : null}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={!!pending}
                      onClick={() => void runAction(`progress-${active.id}`, async () => {
                        const next = Math.min(100, active.progress + 10);
                        const updated = await patchResearchProject(active.id, { progress: next, status: next === 100 ? "completed" : active.status });
                        if (!updated || typeof updated.progress !== "number") throw new Error("Unexpected project response.");
                        setActive({ ...active, ...updated });
                        setProjects((prev) => prev.map((p) => (p.id === active.id ? updated : p)));
                      }, "Could not update project progress.")}
                    >
                      +10% ({active.progress}%)
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label="Delete project"
                      disabled={!!pending}
                      onClick={() => void runAction(`delete-${active.id}`, async () => {
                        if (!window.confirm("Delete this research project and its sources?")) return;
                        await deleteResearchProject(active.id);
                        setActive(null);
                        refresh();
                      }, "Could not delete research project.")}
                      className="text-error"
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
                  <div className="h-full bg-primary-container transition-[width] duration-150" style={{ width: `${active.progress}%` }} />
                </div>

                <div className="space-y-2 border-t border-outline-variant pt-4">
                  <h4 className="font-mono text-[11px] font-medium uppercase tracking-[0.04em] text-on-surface-variant">
                    Sources ({active.sources.length}) · Local entries
                  </h4>
                  <form onSubmit={(e) => void handleAddSource(e)} className="grid gap-2 sm:grid-cols-[1fr_1fr_120px_auto]">
                    <Input placeholder="Source title" value={srcTitle} onChange={(e) => setSrcTitle(e.target.value)} />
                    <Input type="url" placeholder="https://… (optional)" value={srcUrl} onChange={(e) => setSrcUrl(e.target.value)} />
                    <select
                      aria-label="Source type"
                      value={srcType}
                      onChange={(e) => setSrcType(e.target.value as ResearchSourceType)}
                      className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-2 text-[12px] text-on-surface"
                    >
                      <option value="paper">Paper</option>
                      <option value="article">Article</option>
                      <option value="book">Book</option>
                      <option value="video">Video</option>
                      <option value="dataset">Dataset</option>
                      <option value="other">Other</option>
                    </select>
                    <Button type="submit" variant="secondary" disabled={busy || srcTitle.trim().length < 2}>Add</Button>
                  </form>

                  <div className="space-y-2 pt-2">
                    {active.sources.map((s) => (
                      <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2">
                        <div className="min-w-0">
                          <p className="truncate text-[13px] font-medium text-on-surface">{s.title}</p>
                          <div className="mt-0.5 flex flex-wrap items-center gap-2">
                            <Badge variant="default">{s.source_type}</Badge>
                            {s.url ? (
                              <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-[11px] text-secondary hover:underline">
                                <ExternalLink className="h-3 w-3" /> Link
                              </a>
                            ) : null}
                          </div>
                        </div>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label="Remove source"
                          disabled={!!pending}
                          onClick={() => void runAction(`delete-source-${s.id}`, async () => {
                            await deleteResearchSource(active.id, s.id);
                            setActive({ ...active, sources: active.sources.filter((x) => x.id !== s.id) });
                          }, "Could not remove source.")}
                          className="text-on-surface-variant hover:text-error"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
