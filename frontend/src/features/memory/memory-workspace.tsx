"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Archive,
  ArchiveRestore,
  Brain,
  ChevronLeft,
  ChevronRight,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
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
  createMemory,
  deleteMemory,
  listMemories,
  patchMemory,
  updateMemory,
} from "@/services/memory";
import type { Memory, MemoryCreateInput } from "@/types/api";
import { MemoryFormModal } from "@/features/memory/memory-form-modal";

type ArchiveFilter = "all" | "active" | "archived";

const PAGE_SIZE = 12;

const ARCHIVE_TABS: readonly TabOption<ArchiveFilter>[] = [
  { value: "active", label: "Active" },
  { value: "archived", label: "Archived" },
  { value: "all", label: "All" },
];

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function MemoryWorkspace() {
  const router = useRouter();
  const [memories, setMemories] = useState<Memory[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const [archiveFilter, setArchiveFilter] = useState<ArchiveFilter>("active");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [appliedCategory, setAppliedCategory] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [skip, setSkip] = useState(0);
  const [refreshTick, setRefreshTick] = useState(0);

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<"create" | "edit">("create");
  const [editingMemory, setEditingMemory] = useState<Memory | null>(null);
  const [pendingActionId, setPendingActionId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const loadMemories = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function fetchPage() {
      try {
        const data = await listMemories({
          skip,
          limit: PAGE_SIZE,
          category: appliedCategory || undefined,
          is_archived:
            archiveFilter === "all" ? undefined : archiveFilter === "archived",
        });
        if (cancelled) return;
        setMemories(data);
        setSelectedId((prev) => {
          if (prev !== null && data.some((m) => m.id === prev)) return prev;
          return data[0]?.id ?? null;
        });
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/memory");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load memories.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void fetchPage();
    return () => {
      cancelled = true;
    };
  }, [skip, appliedCategory, archiveFilter, refreshTick, router]);

  const filteredMemories = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return memories;
    return memories.filter(
      (m) =>
        m.title.toLowerCase().includes(q) ||
        m.content.toLowerCase().includes(q) ||
        m.category.toLowerCase().includes(q)
    );
  }, [memories, searchQuery]);

  const selectedMemory = useMemo(
    () => filteredMemories.find((m) => m.id === selectedId) ?? filteredMemories[0] ?? null,
    [filteredMemories, selectedId]
  );

  function showNotice(message: string) {
    setStatusNotice(message);
    window.setTimeout(() => {
      setStatusNotice((current) => (current === message ? null : current));
    }, 3000);
  }

  function handleArchiveTabChange(next: ArchiveFilter) {
    setArchiveFilter(next);
    setSkip(0);
    setConfirmDeleteId(null);
    setLoading(true);
  }

  function handleApplyCategory() {
    setAppliedCategory(categoryFilter.trim());
    setSkip(0);
    setLoading(true);
  }

  function handleOpenCreate() {
    setModalMode("create");
    setEditingMemory(null);
    setModalOpen(true);
  }

  function handleOpenEdit(memory: Memory) {
    setModalMode("edit");
    setEditingMemory(memory);
    setModalOpen(true);
  }

  async function handleFormSubmit(values: MemoryCreateInput) {
    if (modalMode === "edit" && editingMemory) {
      const updated = await updateMemory(editingMemory.id, values);
      setMemories((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
      setSelectedId(updated.id);
      showNotice("Memory updated.");
    } else {
      const created = await createMemory(values);
      showNotice("Memory created.");
      if (archiveFilter === "archived") {
        setArchiveFilter("active");
        setSkip(0);
      } else {
        loadMemories();
      }
      setSelectedId(created.id);
    }
  }

  async function handleToggleArchive(memory: Memory) {
    setPendingActionId(memory.id);
    setError(null);
    try {
      const updated = await patchMemory(memory.id, { is_archived: !memory.is_archived });
      showNotice(updated.is_archived ? "Memory archived." : "Memory restored.");
      loadMemories();
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        router.replace("/login?next=/memory");
        return;
      }
      setError(err instanceof Error ? err.message : "Could not update archive status.");
    } finally {
      setPendingActionId(null);
    }
  }

  async function handleDelete(memoryId: number) {
    setPendingActionId(memoryId);
    setError(null);
    try {
      await deleteMemory(memoryId);
      setConfirmDeleteId(null);
      showNotice("Memory deleted.");
      loadMemories();
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        router.replace("/login?next=/memory");
        return;
      }
      setError(err instanceof Error ? err.message : "Could not delete memory.");
    } finally {
      setPendingActionId(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Memory"
        description="Save and manage personal facts and context in your account. You control what is stored, updated, or removed."
        badge={
          <Badge variant="success" dot>
            Live API
          </Badge>
        }
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => void loadMemories()} disabled={loading}>
              <RefreshCw className={loading ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
              <span>Refresh</span>
            </Button>
            <Button variant="primary" size="sm" onClick={handleOpenCreate}>
              <Plus className="h-3.5 w-3.5" />
              <span>New memory</span>
            </Button>
          </>
        }
      />

      {statusNotice ? (
        <div
          role="status"
          className="rounded-sm border border-success-tint/30 bg-success-tint/10 px-3 py-2 text-[13px] text-success-tint"
        >
          {statusNotice}
        </div>
      ) : null}

      {error ? (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2.5 text-[13px] text-error"
        >
          <span className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </span>
          <Button variant="ghost" size="sm" onClick={() => void loadMemories()}>
            Retry
          </Button>
        </div>
      ) : null}

      {/* Controls */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <Tabs
            ariaLabel="Filter memories by archive status"
            options={ARCHIVE_TABS}
            value={archiveFilter}
            onChange={handleArchiveTabChange}
          />
          <Badge variant="numeric">{filteredMemories.length} shown</Badge>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleApplyCategory();
            }}
            className="flex items-end gap-2"
          >
            <div className="w-full sm:w-44">
              <Input
                placeholder="Category (exact)"
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              />
            </div>
            <Button type="submit" variant="secondary" size="md">
              Filter
            </Button>
            {appliedCategory ? (
              <Button
                variant="ghost"
                size="md"
                onClick={() => {
                  setCategoryFilter("");
                  setAppliedCategory("");
                  setSkip(0);
                }}
              >
                Clear
              </Button>
            ) : null}
          </form>

          <div className="w-full sm:w-64">
            <Input
              placeholder="Filter loaded memories…"
              aria-label="Search loaded memories (client-side only)"
              title="Filters currently loaded memories. Semantic search requires a future pgvector backend."
              leftIcon={<Search className="h-3.5 w-3.5" />}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="space-y-3">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
          <Skeleton className="hidden h-72 w-full lg:block" />
        </div>
      ) : filteredMemories.length === 0 ? (
        <EmptyState
          icon={<Brain className="h-5 w-5" />}
          title={appliedCategory || searchQuery ? "No matching memories" : "No memories yet"}
          description={
            appliedCategory || searchQuery
              ? "Try another category, switch between active and archived memories, or change your search words."
              : "Save a useful fact, preference, or piece of context so it remains available in your Synapse workspace."
          }
          action={
            <Button variant="primary" size="sm" onClick={handleOpenCreate}>
              <Plus className="h-3.5 w-3.5" />
              <span>Create first memory</span>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
          {/* Memory list */}
          <div className="space-y-3">
            {filteredMemories.map((memory) => {
              const isSelected = selectedMemory?.id === memory.id;
              return (
                <button
                  key={memory.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(memory.id);
                    setConfirmDeleteId(null);
                  }}
                  className="block w-full text-left focus:outline-none"
                >
                  <Card
                    interactive
                    className={
                      isSelected
                        ? "border-primary/60 bg-surface-container"
                        : undefined
                    }
                  >
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="truncate">{memory.title}</CardTitle>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="secondary">{memory.category}</Badge>
                          {memory.is_archived ? (
                            <Badge variant="warning">Archived</Badge>
                          ) : null}
                        </div>
                      </div>
                      <CardDescription className="line-clamp-2 whitespace-pre-wrap">
                        {memory.content}
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="pt-1">
                      <span className="font-mono text-[11px] text-on-surface-variant tabular-nums">
                        #{memory.id} · {formatDate(memory.created_at)}
                      </span>
                    </CardContent>
                  </Card>
                </button>
              );
            })}

            {/* Pagination */}
            <div className="flex items-center justify-between border-t border-outline-variant pt-4">
              <span className="font-mono text-[12px] text-on-surface-variant tabular-nums">
                Offset {skip} · Page size {PAGE_SIZE}
              </span>
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setSkip((prev) => Math.max(0, prev - PAGE_SIZE))}
                  disabled={skip === 0}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  <span>Previous</span>
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setSkip((prev) => prev + PAGE_SIZE)}
                  disabled={memories.length < PAGE_SIZE}
                >
                  <span>Next</span>
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </div>

          {/* Detail inspector */}
          {selectedMemory ? (
            <aside aria-label="Memory details" className="lg:sticky lg:top-6 lg:self-start">
              <Card elevated>
                <CardHeader>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="secondary">{selectedMemory.category}</Badge>
                    <Badge variant={selectedMemory.is_archived ? "warning" : "success"} dot>
                      {selectedMemory.is_archived ? "Archived" : "Active"}
                    </Badge>
                  </div>
                  <CardTitle className="mt-2 font-display text-[24px] font-normal leading-[28px]">
                    {selectedMemory.title}
                  </CardTitle>
                  <CardDescription className="font-mono text-[11px] tabular-nums">
                    ID #{selectedMemory.id} · Created {formatDate(selectedMemory.created_at)}
                  </CardDescription>
                </CardHeader>

                <CardContent className="space-y-5">
                  <div className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-sm border border-outline-variant bg-surface-lowest p-3 text-[13px] leading-[21px] text-on-surface">
                    {selectedMemory.content}
                  </div>

                  <div className="flex flex-wrap gap-2 border-t border-outline-variant pt-4">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => handleOpenEdit(selectedMemory)}
                      disabled={pendingActionId === selectedMemory.id}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      <span>Edit</span>
                    </Button>

                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => void handleToggleArchive(selectedMemory)}
                      disabled={pendingActionId === selectedMemory.id}
                    >
                      {selectedMemory.is_archived ? (
                        <>
                          <ArchiveRestore className="h-3.5 w-3.5" />
                          <span>Restore</span>
                        </>
                      ) : (
                        <>
                          <Archive className="h-3.5 w-3.5" />
                          <span>Archive</span>
                        </>
                      )}
                    </Button>

                    {confirmDeleteId === selectedMemory.id ? (
                      <div className="flex items-center gap-1.5">
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => void handleDelete(selectedMemory.id)}
                          disabled={pendingActionId === selectedMemory.id}
                        >
                          Confirm delete
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setConfirmDeleteId(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setConfirmDeleteId(selectedMemory.id)}
                        disabled={pendingActionId === selectedMemory.id}
                        className="text-error hover:bg-error-container/30 hover:text-error"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            </aside>
          ) : null}
        </div>
      )}

      <p className="font-mono text-[11px] text-on-surface-variant">
        Note: Text search filters the currently loaded page client-side. Semantic memory retrieval (pgvector) is planned for a future phase.
      </p>

      <MemoryFormModal
        open={modalOpen}
        mode={modalMode}
        initialMemory={editingMemory}
        onClose={() => setModalOpen(false)}
        onSubmit={handleFormSubmit}
      />
    </div>
  );
}
