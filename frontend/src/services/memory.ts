import { apiRequest } from "@/lib/api-client";
import type {
  Memory,
  MemoryCreateInput,
  MemoryDeleteResponse,
  MemoryListParams,
  MemoryPatchInput,
  MemoryUpdateInput,
} from "@/types/api";

export async function listMemories(params: MemoryListParams = {}): Promise<Memory[]> {
  const query = new URLSearchParams();
  if (params.skip !== undefined) query.set("skip", String(params.skip));
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.category && params.category.trim().length > 0) {
    query.set("category", params.category.trim());
  }
  if (params.is_archived !== undefined) {
    query.set("is_archived", String(params.is_archived));
  }
  const suffix = query.toString();
  return apiRequest<Memory[]>(suffix ? `/api/memory?${suffix}` : "/api/memory", {
    method: "GET",
  });
}

export async function getMemoryById(id: number): Promise<Memory> {
  return apiRequest<Memory>(`/api/memory/${id}`, { method: "GET" });
}

export async function createMemory(input: MemoryCreateInput): Promise<Memory> {
  return apiRequest<Memory>("/api/memory", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function updateMemory(id: number, input: MemoryUpdateInput): Promise<Memory> {
  return apiRequest<Memory>(`/api/memory/${id}`, {
    method: "PUT",
    body: JSON.stringify(input),
  });
}

export async function patchMemory(id: number, input: MemoryPatchInput): Promise<Memory> {
  return apiRequest<Memory>(`/api/memory/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteMemory(id: number): Promise<MemoryDeleteResponse> {
  return apiRequest<MemoryDeleteResponse>(`/api/memory/${id}`, {
    method: "DELETE",
  });
}
