import type { AiContextRef, AiMessage } from "@/types/api";

/**
 * Provider-agnostic AI service contract prepared for a future server-side
 * FastAPI model-routing endpoint (never holds API keys in the browser).
 */
export interface AiCompletionRequest {
  conversationId: string;
  messages: readonly AiMessage[];
  contextRefs: readonly AiContextRef[];
  modelId?: string;
}

export interface AiCompletionResult {
  connected: false;
  reason: string;
}

export const AI_PROVIDER_STATUS = {
  connected: false as const,
  label: "Not connected",
  detail:
    "No AI inference backend is configured in Phase 3. Conversations stay in your browser only and no external provider calls or API credits are used.",
};

export async function sendAiMessage(
  request: AiCompletionRequest
): Promise<AiCompletionResult> {
  void request;
  return {
    connected: false,
    reason: AI_PROVIDER_STATUS.detail,
  };
}
