import { apiRequest } from "@/lib/api-client";
import type {
  StudioCanvasDocument,
  StudioWorkspaceCreateInput,
  StudioWorkspaceDetail,
  StudioWorkspaceSummary,
} from "@/types/api";

export async function listStudioWorkspaces(): Promise<StudioWorkspaceSummary[]> {
  return apiRequest<StudioWorkspaceSummary[]>("/api/studio/workspaces", { method: "GET" });
}

export async function getStudioWorkspace(id: number): Promise<StudioWorkspaceDetail> {
  return apiRequest<StudioWorkspaceDetail>(`/api/studio/workspaces/${id}`, { method: "GET" });
}

export async function createStudioWorkspace(
  input: StudioWorkspaceCreateInput
): Promise<StudioWorkspaceDetail> {
  return apiRequest<StudioWorkspaceDetail>("/api/studio/workspaces", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function renameStudioWorkspace(
  id: number,
  input: { name?: string; description?: string | null }
): Promise<StudioWorkspaceSummary> {
  return apiRequest<StudioWorkspaceSummary>(`/api/studio/workspaces/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function duplicateStudioWorkspace(id: number): Promise<StudioWorkspaceDetail> {
  return apiRequest<StudioWorkspaceDetail>(`/api/studio/workspaces/${id}/duplicate`, {
    method: "POST",
  });
}

export async function saveStudioDocument(
  id: number,
  expectedVersion: number,
  canvasData: StudioCanvasDocument
): Promise<StudioWorkspaceDetail> {
  return apiRequest<StudioWorkspaceDetail>(`/api/studio/workspaces/${id}/document`, {
    method: "PUT",
    body: JSON.stringify({
      expected_version: expectedVersion,
      canvas_data: canvasData,
    }),
  });
}

export async function deleteStudioWorkspace(id: number): Promise<void> {
  await apiRequest(`/api/studio/workspaces/${id}`, { method: "DELETE" });
}
