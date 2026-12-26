import { apiRequest } from "@/lib/api-client";
import type {
  KnowledgeCollection,
  KnowledgeCollectionInput,
  KnowledgeEntry,
  KnowledgeEntryInput,
  KnowledgeEntryListParams,
} from "@/types/api";

export async function listCollections(): Promise<KnowledgeCollection[]> {
  return apiRequest<KnowledgeCollection[]>("/api/knowledge/collections", { method: "GET" });
}

export async function createCollection(
  input: KnowledgeCollectionInput
): Promise<KnowledgeCollection> {
  return apiRequest<KnowledgeCollection>("/api/knowledge/collections", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function patchCollection(
  id: number,
  input: Partial<KnowledgeCollectionInput>
): Promise<KnowledgeCollection> {
  return apiRequest<KnowledgeCollection>(`/api/knowledge/collections/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteCollection(id: number): Promise<void> {
  await apiRequest(`/api/knowledge/collections/${id}`, { method: "DELETE" });
}

export async function listEntries(
  params: KnowledgeEntryListParams = {}
): Promise<KnowledgeEntry[]> {
  const query = new URLSearchParams();
  if (params.skip !== undefined) query.set("skip", String(params.skip));
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.collection_id !== undefined) query.set("collection_id", String(params.collection_id));
  if (params.topic && params.topic.trim()) query.set("topic", params.topic.trim());
  if (params.q && params.q.trim()) query.set("q", params.q.trim());
  const suffix = query.toString();
  return apiRequest<KnowledgeEntry[]>(
    suffix ? `/api/knowledge/entries?${suffix}` : "/api/knowledge/entries",
    { method: "GET" }
  );
}

export async function createEntry(input: KnowledgeEntryInput): Promise<KnowledgeEntry> {
  return apiRequest<KnowledgeEntry>("/api/knowledge/entries", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function patchEntry(
  id: number,
  input: Partial<KnowledgeEntryInput>
): Promise<KnowledgeEntry> {
  return apiRequest<KnowledgeEntry>(`/api/knowledge/entries/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteEntry(id: number): Promise<void> {
  await apiRequest(`/api/knowledge/entries/${id}`, { method: "DELETE" });
}
