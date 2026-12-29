import { apiRequest } from "@/lib/api-client";
import type { AiChatResponse, AiContextRef, AiMessage, AiPlanCatalog, AiProviderStatus, AiToolExecutionResult, AiUsageSummary, CreatedDeveloperApiKey, DeveloperApiKeyStatus } from "@/types/api";

/**
 * Browser-safe contract for the authenticated FastAPI AI endpoint. Provider
 * selection and Ollama access stay server-side.
 */
export interface AiCompletionRequest {
  conversationId: string;
  messages: readonly AiMessage[];
  contextRefs: readonly AiContextRef[];
  modelId?: string;
  includeMemory: boolean;
  retrievalMode: "lexical" | "semantic" | "hybrid" | null;
}

export const getAiProviderStatus = () => apiRequest<AiProviderStatus>("/api/ext/ai/status");

export const getDeveloperApiKey = () => apiRequest<DeveloperApiKeyStatus>("/api/ext/ai/api-key");
export const createDeveloperApiKey = () => apiRequest<CreatedDeveloperApiKey>("/api/ext/ai/api-key", { method: "POST" });
export const rotateDeveloperApiKey = () => apiRequest<CreatedDeveloperApiKey>("/api/ext/ai/api-key/rotate", { method: "POST" });
export const revokeDeveloperApiKey = () => apiRequest<void>("/api/ext/ai/api-key", { method: "DELETE" });
export const getAiUsageSummary = () => apiRequest<AiUsageSummary>("/api/ext/ai/usage");
export const getAiPlanCatalog = () => apiRequest<AiPlanCatalog>("/api/ext/ai/plans");

export const approveAiToolCall = (approvalId: number) =>
  apiRequest<AiToolExecutionResult>(`/api/ext/ai/tool-approvals/${approvalId}/approve`, { method: "POST" });

export const denyAiToolCall = (approvalId: number) =>
  apiRequest<void>(`/api/ext/ai/tool-approvals/${approvalId}/deny`, { method: "POST" });

export const reconcileAiToolCall = (approvalId: number) =>
  apiRequest<{ approval_id: number; status: "failed"; error_category: "outcome_unknown"; detail: string }>(
    `/api/ext/ai/tool-approvals/${approvalId}/reconcile`, { method: "POST" },
  );

export const listPendingAiToolApprovals = () =>
  apiRequest<import("@/types/api").AiToolApproval[]>("/api/ext/ai/tool-approvals");

export async function sendAiMessage(
  request: AiCompletionRequest
): Promise<AiChatResponse> {
  return apiRequest<AiChatResponse>("/api/ext/ai/chat", {
    method: "POST",
    body: JSON.stringify({
      conversation_id: request.conversationId,
      messages: request.messages.map((message) => ({ role: message.role, content: message.content })),
      include_memory: request.includeMemory,
      retrieval_mode: request.retrievalMode,
    }),
  });
}
