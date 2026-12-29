"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  BookOpen,
  ExternalLink,
  FolderPlus,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import { ApiClientError } from "@/lib/api-client";
import {
  createCollection,
  createEntry,
  deleteCollection,
  deleteEntry,
  listCollections,
  listEntries,
  patchEntry,
} from "@/services/knowledge";
import type { KnowledgeCollection, KnowledgeEntry } from "@/types/api";

function EntryFormContent({
  mode,
  initialEntry,
  collections,
  defaultCollectionId,
  onClose,
  onSave,
}: {
  mode: "create" | "edit";
  initialEntry?: KnowledgeEntry | null;
  collections: KnowledgeCollection[];
  defaultCollectionId: number | null;
  onClose: () => void;
  onSave: (payload: {
    title: string;
    content: string;
    collection_id: number | null;
    topic: string | null;
    source_url: string | null;
    source_label: string | null;
  }) => Promise<void>;
}) {
  const [title, setTitle] = useState(() => (initialEntry ? initialEntry.title : ""));
  const [topic, setTopic] = useState(() => (initialEntry?.topic ?? ""));
  const [collectionId, setCollectionId] = useState<string>(() => {
    if (initialEntry) return initialEntry.collection_id ? String(initialEntry.collection_id) : "";
    return defaultCollectionId ? String(defaultCollectionId) : "";
  });
  const [sourceUrl, setSourceUrl] = useState(() => initialEntry?.source_url ?? "");
  const [sourceLabel, setSourceLabel] = useState(() => initialEntry?.source_label ?? "");
  const [content, setContent] = useState(() => initialEntry?.content ?? "");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (title.trim().length < 3 || title.trim().length > 150) {
      setError("Title must be 3–150 characters.");
      return;
    }
    if (!content.trim()) {
      setError("Content is required.");
      return;
    }
    setSubmitting(true);
    try {
      await onSave({
        title: title.trim(),
        content,
        collection_id: collectionId ? Number.parseInt(collectionId, 10) : null,
        topic: topic.trim() || null,
        source_url: sourceUrl.trim() || null,
        source_label: sourceLabel.trim() || null,
      });
      onClose();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save knowledge entry.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <button type="button" aria-label="Close modal" onClick={onClose} className="fixed inset-0 bg-black/65" />
      <div className="relative z-10 w-full max-w-xl rounded-md border border-outline-variant bg-surface-low p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-[26px] font-normal text-on-surface">
            {mode === "edit" ? "Edit knowledge entry" : "New knowledge entry"}
          </h2>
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

          <Input label="Title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={150} required />

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5">
              <span className="text-[12px] font-medium text-on-surface">Collection</span>
              <select
                value={collectionId}
                onChange={(e) => setCollectionId(e.target.value)}
                className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface focus:border-primary focus:outline-none"
              >
                <option value="">Unfiled</option>
                {collections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <Input label="Topic" placeholder="e.g. Distributed Systems" value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={60} />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Source URL (optional)" placeholder="https://…" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} maxLength={500} />
            <Input label="Source label (optional)" placeholder="e.g. Paper / Docs" value={sourceLabel} onChange={(e) => setSourceLabel(e.target.value)} maxLength={120} />
          </div>

          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] font-medium text-on-surface">Content</span>
            <textarea
              rows={6}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              className="w-full resize-y rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] leading-[20px] text-on-surface focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              required
            />
          </label>

          <div className="flex justify-end gap-2 border-t border-outline-variant pt-4">
            <Button variant="ghost" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Saving…" : mode === "edit" ? "Save changes" : "Create entry"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function KnowledgeWorkspace() {
  const router = useRouter();
  const [collections, setCollections] = useState<KnowledgeCollection[]>([]);
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [selectedCollectionId, setSelectedCollectionId] = useState<number | null>(null);
  const [selectedEntryId, setSelectedEntryId] = useState<number | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const [newCollectionName, setNewCollectionName] = useState("");
  const [creatingCollection, setCreatingCollection] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<"create" | "edit">("create");
  const [editingEntry, setEditingEntry] = useState<KnowledgeEntry | null>(null);

  const triggerRefresh = useCallback(() => {
    setLoading(true);
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [cols, items] = await Promise.all([
          listCollections(),
          listEntries({
            collection_id: selectedCollectionId ?? undefined,
            q: appliedQuery || undefined,
            limit: 50,
          }),
        ]);
        if (cancelled) return;
        setCollections(cols);
        setEntries(items);
        setSelectedEntryId((prev) =>
          prev !== null && items.some((e) => e.id === prev) ? prev : (items[0]?.id ?? null)
        );
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiClientError && err.status === 401) {
          router.replace("/login?next=/knowledge");
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to load knowledge.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [selectedCollectionId, appliedQuery, refreshTick, router]);

  const selectedEntry = entries.find((e) => e.id === selectedEntryId) ?? entries[0] ?? null;

  async function handleCreateCollection(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = newCollectionName.trim();
    if (!name) return;
    setCreatingCollection(true);
    setError(null);
    try {
      await createCollection({ name });
      setNewCollectionName("");
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create collection.");
    } finally {
      setCreatingCollection(false);
    }
  }

  async function handleDeleteCollection(id: number) {
    if (!window.confirm("Delete this collection? Its entries will be kept as Unfiled.")) return;
    try {
      await deleteCollection(id);
      if (selectedCollectionId === id) setSelectedCollectionId(null);
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete collection.");
    }
  }

  async function handleDeleteEntry(id: number) {
    if (!window.confirm("Delete this knowledge entry?")) return;
    try {
      await deleteEntry(id);
      triggerRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete entry.");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Knowledge"
        description="Keep research notes, references, and topics in collections, with source details that make information easier to revisit."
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
            <Button
              variant="primary"
              size="sm"
              onClick={() => {
                setModalMode("create");
                setEditingEntry(null);
                setModalOpen(true);
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              <span>New entry</span>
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

      <div className="grid gap-5 lg:grid-cols-[240px_minmax(0,1fr)]">
        {/* Collections sidebar */}
        <aside aria-label="Knowledge collections" className="space-y-4">
          <div className="space-y-1">
            <p className="px-2 font-mono text-[11px] font-medium tracking-[0.04em] text-on-surface-variant uppercase">
              Collections
            </p>
            <button
              type="button"
              onClick={() => {
                setSelectedCollectionId(null);
                setLoading(true);
              }}
              className={
                selectedCollectionId === null
                  ? "w-full rounded-sm bg-surface-high px-2.5 py-2 text-left text-[13px] font-medium text-on-surface"
                  : "w-full rounded-sm px-2.5 py-2 text-left text-[13px] text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
              }
            >
              All entries
            </button>

            {collections.map((col) => {
              const active = selectedCollectionId === col.id;
              return (
                <div
                  key={col.id}
                  className={
                    active
                      ? "flex items-center justify-between gap-1 rounded-sm bg-surface-high px-2.5 py-1.5 text-[13px] font-medium text-on-surface"
                      : "flex items-center justify-between gap-1 rounded-sm px-2.5 py-1.5 text-[13px] text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
                  }
                >
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedCollectionId(col.id);
                      setLoading(true);
                    }}
                    className="min-w-0 flex-1 truncate text-left"
                  >
                    {col.name}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteCollection(col.id)}
                    aria-label={`Delete collection ${col.name}`}
                    className="rounded-sm p-1 text-on-surface-variant hover:bg-error-container/30 hover:text-error"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
          </div>

          <form onSubmit={(e) => void handleCreateCollection(e)} className="space-y-2 border-t border-outline-variant pt-4">
            <Input
              placeholder="New collection…"
              aria-label="New collection name"
              value={newCollectionName}
              onChange={(e) => setNewCollectionName(e.target.value)}
              maxLength={80}
            />
            <Button type="submit" variant="secondary" size="sm" className="w-full" disabled={creatingCollection || !newCollectionName.trim()}>
              <FolderPlus className="h-3.5 w-3.5" />
              <span>Add collection</span>
            </Button>
          </form>
        </aside>

        {/* Search + Entries + Reader */}
        <div className="space-y-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setAppliedQuery(searchInput.trim());
              setLoading(true);
            }}
            className="flex flex-col gap-2 sm:flex-row sm:items-end"
          >
            <div className="flex-1">
              <Input
                placeholder="Keyword search (PostgreSQL ILIKE — semantic search planned)…"
                aria-label="Keyword search knowledge entries"
                leftIcon={<Search className="h-3.5 w-3.5" />}
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />
            </div>
            <div className="flex gap-2">
              <Button type="submit" variant="secondary">
                Search
              </Button>
              {appliedQuery ? (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setSearchInput("");
                    setAppliedQuery("");
                    setLoading(true);
                  }}
                >
                  Clear
                </Button>
              ) : null}
            </div>
          </form>

          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : entries.length === 0 ? (
            <EmptyState
              icon={<BookOpen className="h-5 w-5" />}
              title="No knowledge entries yet"
              description="Save a note or reference and group it by topic. If you remove a collection, its entries remain available in Unfiled."
              action={
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => {
                    setModalMode("create");
                    setEditingEntry(null);
                    setModalOpen(true);
                  }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Create first entry</span>
                </Button>
              }
            />
          ) : (
            <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
              <div className="space-y-2.5">
                {entries.map((entry) => {
                  const col = collections.find((c) => c.id === entry.collection_id);
                  const isSelected = selectedEntry?.id === entry.id;
                  return (
                    <button
                      key={entry.id}
                      type="button"
                      onClick={() => setSelectedEntryId(entry.id)}
                      className="block w-full text-left"
                    >
                      <Card interactive className={isSelected ? "border-primary/60 bg-surface-container" : undefined}>
                        <CardHeader>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <CardTitle className="truncate">{entry.title}</CardTitle>
                            <div className="flex gap-1.5">
                              {col ? <Badge variant="secondary">{col.name}</Badge> : <Badge variant="default">Unfiled</Badge>}
                              {entry.topic ? <Badge variant="primary">{entry.topic}</Badge> : null}
                            </div>
                          </div>
                          <CardDescription className="line-clamp-2 whitespace-pre-wrap">
                            {entry.content}
                          </CardDescription>
                        </CardHeader>
                      </Card>
                    </button>
                  );
                })}
              </div>

              {selectedEntry ? (
                <Card elevated className="xl:sticky xl:top-6 xl:self-start">
                  <CardHeader>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedEntry.topic ? <Badge variant="primary">{selectedEntry.topic}</Badge> : null}
                      {selectedEntry.collection_id ? (
                        <Badge variant="secondary">
                          {collections.find((c) => c.id === selectedEntry.collection_id)?.name ?? "Collection"}
                        </Badge>
                      ) : (
                        <Badge variant="default">Unfiled</Badge>
                      )}
                    </div>
                    <CardTitle className="mt-2 font-display text-[24px] font-normal leading-[28px]">
                      {selectedEntry.title}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-sm border border-outline-variant bg-surface-lowest p-3 text-[13px] leading-[21px] text-on-surface">
                      {selectedEntry.content}
                    </div>

                    {selectedEntry.source_url ? (
                      <a
                        href={selectedEntry.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 text-[12px] font-medium text-secondary hover:underline"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                        <span>{selectedEntry.source_label || selectedEntry.source_url}</span>
                      </a>
                    ) : null}

                    <div className="flex gap-2 border-t border-outline-variant pt-4">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setModalMode("edit");
                          setEditingEntry(selectedEntry);
                          setModalOpen(true);
                        }}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        <span>Edit</span>
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void handleDeleteEntry(selectedEntry.id)}
                        className="text-error hover:bg-error-container/30 hover:text-error"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ) : null}
            </div>
          )}

          <p className="font-mono text-[11px] text-on-surface-variant">
            Note: Search uses keyword matching (SQL ILIKE). Semantic embeddings, pgvector, knowledge graph, and RAG are planned for future phases.
          </p>
        </div>
      </div>

      {modalOpen ? (
        <EntryFormContent
          key={modalMode === "edit" && editingEntry ? `edit-${editingEntry.id}` : "create"}
          mode={modalMode}
          initialEntry={editingEntry}
          collections={collections}
          defaultCollectionId={selectedCollectionId}
          onClose={() => setModalOpen(false)}
          onSave={async (payload) => {
            if (modalMode === "edit" && editingEntry) {
              await patchEntry(editingEntry.id, payload);
            } else {
              await createEntry(payload);
            }
            triggerRefresh();
          }}
        />
      ) : null}
    </div>
  );
}
