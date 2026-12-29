"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Compass,
  Copy,
  Pencil,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiClientError } from "@/lib/api-client";
import {
  createStudioWorkspace,
  deleteStudioWorkspace,
  duplicateStudioWorkspace,
  getStudioWorkspace,
  listStudioWorkspaces,
  renameStudioWorkspace,
} from "@/services/studio";
import type {
  StudioTemplate,
  StudioWorkspaceDetail,
  StudioWorkspaceSummary,
} from "@/types/api";
import { StudioCanvasEditor } from "@/features/studio/studio-editor";
import { getTemplateDocument, STUDIO_TEMPLATES } from "@/features/studio/templates";

function CreateWorkspaceModal({
  onClose,
  onCreate,
}: {
  onClose: () => void;
  onCreate: (name: string, template: StudioTemplate) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [template, setTemplate] = useState<StudioTemplate>("architecture");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError("Workspace name is required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onCreate(trimmed, template);
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create workspace.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <button type="button" aria-label="Close modal" onClick={onClose} className="fixed inset-0 bg-black/65" />
      <div className="relative z-10 w-full max-w-lg rounded-md border border-outline-variant bg-surface-low p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-[26px] font-normal text-on-surface">New Studio workspace</h2>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {error ? (
            <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
              {error}
            </div>
          ) : null}

          <Input
            label="Workspace name"
            placeholder="e.g. System Architecture v1"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            required
          />

          <div className="space-y-2">
            <p className="text-[12px] font-medium text-on-surface">Starter template</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {STUDIO_TEMPLATES.map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => setTemplate(tpl.id)}
                  className={
                    template === tpl.id
                      ? "rounded-sm border border-primary bg-surface-high p-3 text-left"
                      : "rounded-sm border border-outline-variant bg-surface-container p-3 text-left hover:bg-surface-high"
                  }
                >
                  <p className="text-[13px] font-medium text-on-surface">{tpl.label}</p>
                  <p className="mt-0.5 text-[11px] text-on-surface-variant">{tpl.description}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 border-t border-outline-variant pt-4">
            <Button variant="ghost" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Creating…" : "Create workspace"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function StudioWorkspaceView() {
  const router = useRouter();
  const [workspaces, setWorkspaces] = useState<StudioWorkspaceSummary[]>([]);
  const [activeWorkspace, setActiveWorkspace] = useState<StudioWorkspaceDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDoc, setLoadingDoc] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [editorEpoch, setEditorEpoch] = useState(0);

  const openWorkspace = useCallback(
    async (id: number) => {
      setLoadingDoc(true);
      setError(null);
      try {
        const detail = await getStudioWorkspace(id);
        setActiveWorkspace(detail);
        setEditorEpoch((n) => n + 1);
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/studio");
          return;
        }
        setError(err instanceof Error ? err.message : "Could not open workspace.");
      } finally {
        setLoadingDoc(false);
      }
    },
    [router]
  );

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const list = await listStudioWorkspaces();
        if (cancelled) return;
        setWorkspaces(list);
        if (list.length > 0 && !activeWorkspace && list[0]) {
          const first = await getStudioWorkspace(list[0].id);
          if (!cancelled) setActiveWorkspace(first);
        }
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/studio");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load Studio workspaces.");
      } finally {
        if (!cancelled) setLoadingList(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshTick, router]);

  async function handleCreate(name: string, template: StudioTemplate) {
    const created = await createStudioWorkspace({
      name,
      template,
      canvas_data: getTemplateDocument(template),
    });
    setWorkspaces((prev) => [created, ...prev]);
    setActiveWorkspace(created);
    setEditorEpoch((n) => n + 1);
  }

  async function handleRename(ws: StudioWorkspaceSummary) {
    const nextName = window.prompt("Rename workspace:", ws.name)?.trim();
    if (!nextName || nextName === ws.name) return;
    try {
      const updated = await renameStudioWorkspace(ws.id, { name: nextName });
      setWorkspaces((prev) => prev.map((w) => (w.id === ws.id ? updated : w)));
      setActiveWorkspace((curr) => (curr && curr.id === ws.id ? { ...curr, name: updated.name } : curr));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rename workspace.");
    }
  }

  async function handleDuplicate(ws: StudioWorkspaceSummary) {
    try {
      const clone = await duplicateStudioWorkspace(ws.id);
      setWorkspaces((prev) => [clone, ...prev]);
      setActiveWorkspace(clone);
      setEditorEpoch((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not duplicate workspace.");
    }
  }

  async function handleDelete(ws: StudioWorkspaceSummary) {
    if (!window.confirm(`Delete workspace "${ws.name}" permanently?`)) return;
    try {
      await deleteStudioWorkspace(ws.id);
      const remaining = workspaces.filter((w) => w.id !== ws.id);
      setWorkspaces(remaining);
      if (activeWorkspace?.id === ws.id) {
        if (remaining[0]) {
          await openWorkspace(remaining[0].id);
        } else {
          setActiveWorkspace(null);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete workspace.");
    }
  }

  return (
    <div className="flex h-[calc(100dvh-7rem)] min-h-[580px] flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h2 className="font-display text-[28px] leading-none tracking-[-0.02em] text-on-surface">
            Synapse Studio
          </h2>
          <Badge variant="success" dot>
            Live · JSONB
          </Badge>
          {activeWorkspace ? (
            <span className="hidden truncate font-mono text-[12px] text-on-surface-variant md:inline">
              / {activeWorkspace.name}
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="primary" size="sm" onClick={() => setCreateModalOpen(true)}>
            <Plus className="h-3.5 w-3.5" />
            <span>New workspace</span>
          </Button>
        </div>
      </div>

      {error ? (
        <div role="alert" className="flex items-center justify-between gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </span>
          <Button variant="ghost" size="sm" onClick={() => setRefreshTick((t) => t + 1)}>
            Retry
          </Button>
        </div>
      ) : null}

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[220px_minmax(0,1fr)]">
        {/* Workspaces sidebar */}
        <aside aria-label="Studio workspaces" className="flex flex-col gap-2 overflow-y-auto rounded-md border border-outline-variant bg-surface-low p-2.5">
          <p className="px-1.5 font-mono text-[11px] font-medium tracking-[0.04em] text-on-surface-variant uppercase">
            Workspaces ({workspaces.length})
          </p>

          {loadingList ? (
            <div className="space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : workspaces.length === 0 ? (
            <p className="px-1.5 text-[12px] text-on-surface-variant">
              Create your first visual workspace.
            </p>
          ) : (
            <div className="space-y-1">
              {workspaces.map((ws) => {
                const isActive = activeWorkspace?.id === ws.id;
                return (
                  <div
                    key={ws.id}
                    className={
                      isActive
                        ? "rounded-sm border border-primary/40 bg-surface-high p-2"
                        : "rounded-sm border border-transparent p-2 hover:bg-surface-container"
                    }
                  >
                    <button
                      type="button"
                      onClick={() => void openWorkspace(ws.id)}
                      className="w-full text-left"
                    >
                      <p className="truncate text-[13px] font-medium text-on-surface">{ws.name}</p>
                      <p className="font-mono text-[10px] text-on-surface-variant">
                        {ws.template} · v{ws.version}
                      </p>
                    </button>
                    <div className="mt-1.5 flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => void handleRename(ws)}
                        aria-label={`Rename ${ws.name}`}
                        className="rounded-sm p-1 text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDuplicate(ws)}
                        aria-label={`Duplicate ${ws.name}`}
                        className="rounded-sm p-1 text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
                      >
                        <Copy className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(ws)}
                        aria-label={`Delete ${ws.name}`}
                        className="rounded-sm p-1 text-on-surface-variant hover:bg-error-container/30 hover:text-error"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="mt-auto border-t border-outline-variant pt-2 text-[11px] text-on-surface-variant">
            <p className="font-mono">Double-click node to edit.</p>
            <p className="font-mono">Drag handle to connect.</p>
            <p className="font-mono">Powered by React Flow (MIT).</p>
          </div>
        </aside>

        {/* Canvas area */}
        <div className="min-h-0 flex-1">
          {loadingDoc ? (
            <Skeleton className="h-full min-h-[480px] w-full" />
          ) : activeWorkspace ? (
            <StudioCanvasEditor
              key={`${activeWorkspace.id}-${editorEpoch}`}
              workspace={activeWorkspace}
              onVersionChange={(nextVersion) => {
                setWorkspaces((prev) =>
                  prev.map((w) => (w.id === activeWorkspace.id ? { ...w, version: nextVersion } : w))
                );
              }}
              onReloadWorkspace={() => void openWorkspace(activeWorkspace.id)}
              onUnauthorized={() => router.replace("/login?next=/studio")}
            />
          ) : (
            <EmptyState
              icon={<Compass className="h-6 w-6" />}
              title="Create your first Studio workspace"
              description="Create a visual workspace for flowcharts, mind maps, system designs, or brainstorming. Your boards are saved to your account so you can return to them later."
              action={
                <Button variant="primary" size="sm" onClick={() => setCreateModalOpen(true)}>
                  <Plus className="h-3.5 w-3.5" />
                  <span>New workspace</span>
                </Button>
              }
              className="h-full min-h-[480px]"
            />
          )}
        </div>
      </div>

      {createModalOpen ? (
        <CreateWorkspaceModal
          onClose={() => setCreateModalOpen(false)}
          onCreate={handleCreate}
        />
      ) : null}
    </div>
  );
}
