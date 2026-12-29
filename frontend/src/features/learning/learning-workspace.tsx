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
  adoptLearningProposal,
  decideLearningProposal,
  getRetrievalStrategy,
  getLearningInsights,
  listLearningProposals,
  listRetrievalStrategyVersions,
  listLearningPaths,
  patchLearningLesson,
  rollbackRetrievalStrategy,
  createEvaluationDataset,
  runRetrievalEvaluation,
  createProposalFromEvaluation,
} from "@/services/workspace-ext";
import { listMemories } from "@/services/memory";
import type { EvaluationRun, LearningPath, LearningProposal, Memory, RecurringLearningPattern, RetrievalStrategyVersion, RetrievalStrategyWeights } from "@/types/api";

export function LearningWorkspace() {
  const [paths, setPaths] = useState<LearningPath[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [lessonDrafts, setLessonDrafts] = useState<Record<number, string>>({});
  const [tick, setTick] = useState(0);
  const [pending, setPending] = useState<string | null>(null);
  const [proposals, setProposals] = useState<LearningProposal[]>([]);
  const [strategy, setStrategy] = useState<RetrievalStrategyVersion | null>(null);
  const [strategyVersions, setStrategyVersions] = useState<RetrievalStrategyVersion[]>([]);
  const [patterns, setPatterns] = useState<RecurringLearningPattern[]>([]);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [evaluationQuery, setEvaluationQuery] = useState("");
  const [relevantMemoryIds, setRelevantMemoryIds] = useState<number[]>([]);
  const [evaluationDatasetId, setEvaluationDatasetId] = useState<number | null>(null);
  const [evaluationRun, setEvaluationRun] = useState<EvaluationRun | null>(null);
  const [candidateWeights, setCandidateWeights] = useState<RetrievalStrategyWeights>({
    lexical: 0.65, semantic: 0, confidence: 0.15, importance: 0.15, recency: 0.05,
  });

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

  useEffect(() => {
    let cancelled = false;
    async function loadGovernance() {
      try {
        const [proposalRows, active, versions, insightResponse, memoryRows] = await Promise.all([
          listLearningProposals(), getRetrievalStrategy(), listRetrievalStrategyVersions(), getLearningInsights(),
          listMemories({ limit: 100, is_archived: false }),
        ]);
        if (!cancelled) {
          setProposals(proposalRows);
          setStrategy(active);
          setStrategyVersions(versions);
          setPatterns(insightResponse.recurring_patterns);
          setMemories(memoryRows);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load adaptive strategy status.");
      }
    }
    void loadGovernance();
    return () => { cancelled = true; };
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

  async function handleRunEvaluation() {
    if (evaluationQuery.trim().length < 2 || relevantMemoryIds.length === 0) return;
    const total = Object.values(candidateWeights).reduce((sum, value) => sum + value, 0);
    if (Math.abs(total - 1) > 0.000001) {
      setError("Candidate weights must add up to 1.00.");
      return;
    }
    await runAction("evaluation", async () => {
      let datasetId = evaluationDatasetId;
      if (datasetId === null) {
        const dataset = await createEvaluationDataset({
          name: `Retrieval evaluation: ${evaluationQuery.trim().slice(0, 80)}`,
          cases: [{ query: evaluationQuery.trim(), relevant_memory_ids: relevantMemoryIds }],
        });
        if (!dataset || typeof dataset.id !== "number") throw new Error("Unexpected evaluation dataset response.");
        datasetId = dataset.id;
        setEvaluationDatasetId(datasetId);
      }
      if (datasetId === null) throw new Error("Evaluation dataset was not saved.");
      const result = await runRetrievalEvaluation(datasetId, {
        candidate_version: `user-candidate-${Date.now()}`,
        candidate_weights: candidateWeights,
        retrieval_mode: "lexical",
        k: 5,
      });
      if (!result || typeof result.id !== "number" || !result.metrics?.baseline || !result.metrics?.candidate) {
        throw new Error("Unexpected evaluation response.");
      }
      setEvaluationRun(result);
    }, "Could not run retrieval evaluation.");
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Learning"
        description="Break a subject into learning paths and lessons, and record your study progress. Personalized AI recommendations are not available yet."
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
          description="Start with a subject or skill, add lessons in a useful order, and mark each one complete as you study."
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

      <Card>
        <CardHeader>
          <CardTitle>Evaluate memory retrieval</CardTitle>
          <CardDescription>
            Label memories that should match a query, then compare the current strategy with your candidate weights. A measured improvement can become a proposal; it will not change retrieval until you approve and adopt it.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="block space-y-1 text-sm text-on-surface">
            <span>Evaluation query</span>
            <Input value={evaluationQuery} disabled={evaluationDatasetId !== null || !!pending} onChange={(event) => setEvaluationQuery(event.target.value)} maxLength={1000} placeholder="What should these memories help answer?" />
          </label>
          <fieldset className="space-y-2">
            <legend className="text-sm text-on-surface">Memories that are relevant to this query</legend>
            {memories.length === 0 ? <p className="text-sm text-on-surface-variant">Save at least one active memory before creating a labelled evaluation.</p> : (
              <div className="grid gap-2 sm:grid-cols-2">
                {memories.map((memory) => <label key={memory.id} className="flex min-w-0 items-start gap-2 rounded-sm border border-outline-variant px-3 py-2 text-sm">
                  <input
                    type="checkbox"
                    checked={relevantMemoryIds.includes(memory.id)}
                    disabled={evaluationDatasetId !== null || !!pending}
                    onChange={(event) => setRelevantMemoryIds((current) => event.target.checked ? [...current, memory.id] : current.filter((id) => id !== memory.id))}
                    className="mt-0.5"
                  />
                  <span className="min-w-0 break-words">{memory.title}</span>
                </label>)}
              </div>
            )}
          </fieldset>
          <div>
            <p className="mb-2 text-sm text-on-surface">Candidate ranking weights (must total 1.00)</p>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {(Object.keys(candidateWeights) as Array<keyof RetrievalStrategyWeights>).map((key) => (
                <label key={key} className="space-y-1 text-xs capitalize text-on-surface-variant">
                  <span>{key}</span>
                  <Input aria-label={`${key} candidate weight`} type="number" min="0" max="1" step="0.01" value={candidateWeights[key]} disabled={evaluationDatasetId !== null || !!pending} onChange={(event) => setCandidateWeights((current) => ({ ...current, [key]: Number(event.target.value) }))} />
                </label>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" disabled={!!pending || evaluationQuery.trim().length < 2 || relevantMemoryIds.length === 0 || memories.length === 0} onClick={() => void handleRunEvaluation()}>
              {evaluationDatasetId === null ? "Create labelled test and evaluate" : "Run evaluation again"}
            </Button>
            {evaluationDatasetId !== null && !pending ? <Button variant="ghost" onClick={() => { setEvaluationDatasetId(null); setEvaluationRun(null); }}>Start a different evaluation</Button> : null}
          </div>
          {evaluationRun ? (
            <div className="space-y-2 rounded-sm border border-outline-variant bg-surface-container p-3" aria-live="polite">
              <p className="text-sm font-medium text-on-surface">Evaluation {evaluationRun.id} · baseline {evaluationRun.baseline_version} vs {evaluationRun.candidate_version}</p>
              <p className="text-xs text-on-surface-variant">
                Precision@5 {evaluationRun.metrics.baseline.precision_at_k} → {evaluationRun.metrics.candidate.precision_at_k}; recall@5 {evaluationRun.metrics.baseline.recall_at_k} → {evaluationRun.metrics.candidate.recall_at_k}; MRR {evaluationRun.metrics.baseline.mean_reciprocal_rank} → {evaluationRun.metrics.candidate.mean_reciprocal_rank}.
              </p>
              {evaluationRun.metrics.confidence_assessment && evaluationRun.metrics.impact_assessment ? (
                <p className="text-xs text-on-surface-variant">
                  Evidence: {evaluationRun.metrics.confidence_assessment.grade} heuristic ({evaluationRun.metrics.confidence_assessment.case_count} cases, {evaluationRun.metrics.confidence_assessment.label_count} labels; not a calibrated probability). Impact: {evaluationRun.metrics.impact_assessment.scope}; regression screen {evaluationRun.metrics.impact_assessment.regression_screen}. {evaluationRun.metrics.impact_assessment.reversibility}
                </p>
              ) : null}
              <Button variant="secondary" size="sm" disabled={!!pending} onClick={() => void runAction("evaluation-proposal", async () => { await createProposalFromEvaluation(evaluationRun.id); setEvaluationRun(null); setEvaluationDatasetId(null); refresh(); }, "Only a measured, non-regressing improvement can become a proposal.")}>Create governed proposal from this evidence</Button>
              <p className="text-xs text-on-surface-variant">A proposal requires your review. It cannot alter the active strategy by itself.</p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Retrieval strategy governance</CardTitle>
          <CardDescription>
            Evaluated retrieval proposals can affect memory ranking only after you approve and adopt them. This does not change permissions or run external tools.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {patterns.length ? (
            <section aria-labelledby="recurring-patterns-heading" className="rounded-sm border border-outline-variant bg-surface-container px-3 py-3">
              <h3 id="recurring-patterns-heading" className="text-sm font-medium text-on-surface">Repeated feedback patterns · review required</h3>
              <ul className="mt-2 space-y-2">
                {patterns.map((pattern) => <li key={`${pattern.signal_type}:${pattern.signal_key}`} className="text-sm text-on-surface-variant">
                  {pattern.suggested_interpretation} for “{pattern.signal_key.replace(/^user\.(feedback|correction)\./, "") }” · {pattern.evidence_count} explicit signals · confidence {Math.round(pattern.confidence * 100)}%.
                </li>)}
              </ul>
              <p className="mt-2 text-xs text-on-surface-variant">These are suggestions from repeated explicit feedback. They are not saved preferences and do not change runtime behavior.</p>
            </section>
          ) : null}
          <div className="rounded-sm border border-outline-variant bg-surface-container px-3 py-2 text-sm">
            <p className="font-medium text-on-surface">{strategy?.baseline ? "Baseline strategy active" : strategy?.version ? `Strategy version ${strategy.version} active` : "Loading strategy…"}</p>
            {strategy ? <p className="mt-1 text-xs text-on-surface-variant">Mode: {strategy.mode}. Weights: lexical {strategy.weights.lexical.toFixed(2)}, semantic {strategy.weights.semantic.toFixed(2)}, confidence {strategy.weights.confidence.toFixed(2)}, importance {strategy.weights.importance.toFixed(2)}, recency {strategy.weights.recency.toFixed(2)}.</p> : null}
          </div>
          {strategyVersions.filter((version) => !version.active).length ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-on-surface-variant">Rollback to a prior version:</span>
              {strategyVersions.filter((version) => !version.active).map((version) => (
                <Button key={version.version_id} variant="secondary" size="sm" disabled={!!pending || version.version_id === null} onClick={() => void runAction(`rollback-${version.version_id}`, async () => { await rollbackRetrievalStrategy(version.version_id!); refresh(); }, "Could not roll back retrieval strategy.")}>
                  Version {version.version}
                </Button>
              ))}
            </div>
          ) : null}
          {proposals.filter((proposal) => proposal.target_type === "retrieval_strategy").length === 0 ? (
            <p className="text-sm text-on-surface-variant">No retrieval proposals yet. Evaluation runs and proposals are created from labelled memory tests; outcome signals alone do not change this strategy.</p>
          ) : (
            <div className="space-y-2">
              {proposals.filter((proposal) => proposal.target_type === "retrieval_strategy").map((proposal) => (
                <div key={proposal.id} className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-outline-variant px-3 py-2">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-on-surface">{proposal.candidate_version} · {proposal.status}</p>
                    <p className="text-xs text-on-surface-variant">{proposal.reason}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {proposal.status === "proposed" ? <>
                      <Button variant="secondary" size="sm" disabled={!!pending} onClick={() => void runAction(`approve-${proposal.id}`, async () => { await decideLearningProposal(proposal.id, "approved"); refresh(); }, "Could not approve proposal.")}>Approve</Button>
                      <Button variant="ghost" size="sm" disabled={!!pending} onClick={() => void runAction(`reject-${proposal.id}`, async () => { await decideLearningProposal(proposal.id, "rejected"); refresh(); }, "Could not reject proposal.")}>Reject</Button>
                    </> : null}
                    {proposal.status === "approved" && proposal.evaluation_run_id !== null ? <Button variant="primary" size="sm" disabled={!!pending} onClick={() => void runAction(`adopt-${proposal.id}`, async () => { await adoptLearningProposal(proposal.id); refresh(); }, "Could not adopt retrieval strategy.")}>Adopt strategy</Button> : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
