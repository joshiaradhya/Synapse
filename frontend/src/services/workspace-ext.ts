import { apiRequest, apiRequestWithMetadata } from "@/lib/api-client";
import {
  buildExecutionHistoryQuery,
  isAcceptedExecution,
  isExecutionAttempts,
  isExecutionDetail,
  isExecutionHistory,
} from "@/features/automations/execution-ui";
import type {
  AutomationAction,
  AutomationExecutionAccepted,
  AutomationExecutionDetail,
  AutomationExecutionStatus,
  AutomationItem,
  AutomationTrigger,
  EvaluationDataset,
  EvaluationRun,
  IntegrationCatalogItem,
  LearningLesson,
  LearningPath,
  LearningProposal,
  RetrievalStrategyVersion,
  RetrievalStrategyWeights,
  RecurringLearningPattern,
  ResearchProjectDetail,
  ResearchProjectSummary,
  ResearchSource,
  ResearchSourceType,
  ResearchStatus,
  UserSettings,
  UserProfile,
  NotificationItem,
  NotificationList,
  McpConnectionSummary,
  McpConnectionCreateResult,
  McpToolSummary,
  McpCapabilitySummary,
  McpToolExecutionSummary,
} from "@/types/api";

export const listMcpConnections = () =>
  apiRequest<McpConnectionSummary[]>("/api/ext/integrations/mcp/connections");

export const createMcpConnection = (input: { name: string; server_url: string }) =>
  apiRequest<McpConnectionCreateResult>("/api/ext/integrations/mcp/connections", {
    method: "POST",
    body: JSON.stringify(input),
  });

export const listMcpConnectionTools = (connectionId: number) =>
  apiRequest<McpToolSummary[]>(`/api/ext/integrations/mcp/connections/${connectionId}/tools`);

export const listMcpConnectionCapabilities = (connectionId: number) =>
  apiRequest<McpCapabilitySummary>(`/api/ext/integrations/mcp/connections/${connectionId}/capabilities`);

export const setMcpToolPermission = (connectionId: number, toolName: string, allow: boolean) =>
  apiRequest<{ name: string; policy: "allow" | "deny"; approval_required: boolean }>(
    `/api/ext/integrations/mcp/connections/${connectionId}/tools/${encodeURIComponent(toolName)}/permission`,
    { method: "PUT", body: JSON.stringify({ allow, approval_required: true }) },
  );

export const listMcpToolExecutions = (connectionId: number) =>
  apiRequest<McpToolExecutionSummary[]>(`/api/ext/integrations/mcp/connections/${connectionId}/executions?limit=20`);

export const disconnectMcpConnection = (connectionId: number) =>
  apiRequest<import("@/types/api").McpDisconnectResult>(`/api/ext/integrations/mcp/connections/${connectionId}`, { method: "DELETE" });

export const listNotifications = (skip = 0, limit = 30, unreadOnly = false) =>
  apiRequest<NotificationList>(`/api/ext/notifications?skip=${skip}&limit=${limit}&unread_only=${unreadOnly}`);

export const markNotificationRead = (id: number) =>
  apiRequest<NotificationItem>(`/api/ext/notifications/${id}/read`, { method: "PATCH" });

export const markAllNotificationsRead = () =>
  apiRequest<{ updated_count: number }>("/api/ext/notifications/read-all", { method: "POST" });

// Research
export const listResearchProjects = (q?: string) =>
  apiRequest<ResearchProjectSummary[]>(
    q && q.trim()
      ? `/api/ext/research/projects?q=${encodeURIComponent(q.trim())}`
      : "/api/ext/research/projects"
  );
export const getResearchProject = (id: number) =>
  apiRequest<ResearchProjectDetail>(`/api/ext/research/projects/${id}`);
export const createResearchProject = (input: {
  title: string;
  question?: string | null;
  notes?: string | null;
  status?: ResearchStatus;
  progress?: number;
  knowledge_collection_id?: number | null;
  memory_id?: number | null;
}) =>
  apiRequest<ResearchProjectDetail>("/api/ext/research/projects", {
    method: "POST",
    body: JSON.stringify(input),
  });
export const patchResearchProject = (
  id: number,
  input: Partial<{
    title: string;
    question: string | null;
    notes: string | null;
    status: ResearchStatus;
    progress: number;
  }>
) =>
  apiRequest<ResearchProjectSummary>(`/api/ext/research/projects/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
export const deleteResearchProject = (id: number) =>
  apiRequest(`/api/ext/research/projects/${id}`, { method: "DELETE" });
export const addResearchSource = (
  projectId: number,
  input: {
    title: string;
    url?: string | null;
    author?: string | null;
    source_type?: ResearchSourceType;
    notes?: string | null;
  }
) =>
  apiRequest<ResearchSource>(`/api/ext/research/projects/${projectId}/sources`, {
    method: "POST",
    body: JSON.stringify(input),
  });
export const deleteResearchSource = (projectId: number, sourceId: number) =>
  apiRequest(`/api/ext/research/projects/${projectId}/sources/${sourceId}`, {
    method: "DELETE",
  });

// Learning
export const listLearningPaths = () => apiRequest<LearningPath[]>("/api/ext/learning/paths");
export const createLearningPath = (input: {
  title: string;
  topic?: string | null;
  description?: string | null;
  goal_id?: number | null;
}) =>
  apiRequest<LearningPath>("/api/ext/learning/paths", {
    method: "POST",
    body: JSON.stringify(input),
  });
export const deleteLearningPath = (id: number) =>
  apiRequest(`/api/ext/learning/paths/${id}`, { method: "DELETE" });
export const addLearningLesson = (
  pathId: number,
  input: { title: string; study_minutes?: number; knowledge_entry_id?: number | null }
) =>
  apiRequest<LearningLesson>(`/api/ext/learning/paths/${pathId}/lessons`, {
    method: "POST",
    body: JSON.stringify(input),
  });
export const patchLearningLesson = (
  pathId: number,
  lessonId: number,
  input: Partial<{ title: string; is_completed: boolean; study_minutes: number }>
) =>
  apiRequest<LearningLesson>(`/api/ext/learning/paths/${pathId}/lessons/${lessonId}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
export const deleteLearningLesson = (pathId: number, lessonId: number) =>
  apiRequest(`/api/ext/learning/paths/${pathId}/lessons/${lessonId}`, { method: "DELETE" });
export const listLearningProposals = () => apiRequest<LearningProposal[]>("/api/ext/learning/proposals");
export const createEvaluationDataset = (input: {
  name: string;
  cases: Array<{ query: string; relevant_memory_ids: number[] }>;
}) => apiRequest<EvaluationDataset>("/api/ext/learning/evaluation/datasets", {
  method: "POST", body: JSON.stringify(input),
});
export const runRetrievalEvaluation = (datasetId: number, input: {
  candidate_version: string;
  candidate_weights: RetrievalStrategyWeights;
  retrieval_mode: "lexical" | "semantic" | "hybrid";
  k: number;
}) => apiRequest<EvaluationRun>(`/api/ext/learning/evaluation/datasets/${datasetId}/runs`, {
  method: "POST", body: JSON.stringify(input),
});
export const createProposalFromEvaluation = (runId: number) =>
  apiRequest<LearningProposal>(`/api/ext/learning/evaluation/runs/${runId}/proposal`, { method: "POST" });
export const recordLearningFeedback = (input: {
  kind: "feedback" | "correction" | "context_usefulness";
  topic: string;
  outcome: "positive" | "negative" | "neutral";
  idempotency_key: string;
}) => apiRequest("/api/ext/learning/feedback", { method: "POST", body: JSON.stringify(input) });
export const getLearningInsights = () =>
  apiRequest<{ recurring_patterns: RecurringLearningPattern[] }>("/api/ext/learning/insights");
export const decideLearningProposal = (id: number, status: "approved" | "rejected" | "withdrawn") =>
  apiRequest<LearningProposal>(`/api/ext/learning/proposals/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
export const adoptLearningProposal = (id: number) =>
  apiRequest<RetrievalStrategyVersion>(`/api/ext/learning/proposals/${id}/adopt`, { method: "POST" });
export const getRetrievalStrategy = () =>
  apiRequest<RetrievalStrategyVersion>("/api/ext/learning/retrieval-strategy");
export const listRetrievalStrategyVersions = () =>
  apiRequest<RetrievalStrategyVersion[]>("/api/ext/learning/retrieval-strategy/versions");
export const rollbackRetrievalStrategy = (versionId: number) =>
  apiRequest<RetrievalStrategyVersion>("/api/ext/learning/retrieval-strategy/rollback", {
    method: "POST", body: JSON.stringify({ version_id: versionId }),
  });

// Integrations
export const listIntegrations = () => apiRequest<IntegrationCatalogItem[]>("/api/ext/integrations");
export const patchIntegration = (
  providerKey: string,
  input: { is_pinned?: boolean; notes?: string | null }
) =>
  apiRequest<IntegrationCatalogItem>(`/api/ext/integrations/${providerKey}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });

export interface McpRegistryListing {
  name: string;
  version: string;
  description: string;
  status: string;
  is_latest: boolean;
  categories: string[];
  package_types: string[];
  transports: string[];
  registry_source: "official_mcp_registry";
  trust_status: "registry_published_unverified";
  connected: false;
  install_supported: false;
}

export interface McpRegistryPage {
  items: McpRegistryListing[];
  next_cursor: string | null;
}

export const discoverMcpServers = (search: string, cursor?: string) => {
  const params = new URLSearchParams({ search, limit: "20" });
  if (cursor) params.set("cursor", cursor);
  return apiRequest<McpRegistryPage>(`/api/ext/integrations/mcp/discover?${params.toString()}`);
};

// Automations
export const listAutomations = (skip?: number, limit = 100) =>
  apiRequest<AutomationItem[]>(skip === undefined
    ? "/api/ext/automations"
    : `/api/ext/automations/?skip=${skip}&limit=${limit}`);
export const createAutomation = (input: {
  name: string;
  description?: string | null;
  trigger_type: AutomationTrigger;
  action_type: AutomationAction;
  action_label?: string | null;
}) =>
  apiRequest<AutomationItem>("/api/ext/automations", {
    method: "POST",
    body: JSON.stringify(input),
  });
export const patchAutomation = (id: number, input: Partial<{ is_enabled: boolean; name: string }>) =>
  apiRequest<AutomationItem>(`/api/ext/automations/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
export const runAutomation = (id: number) =>
  apiRequest<AutomationItem>(`/api/ext/automations/${id}/run`, { method: "POST" });
export const deleteAutomation = (id: number) =>
  apiRequest(`/api/ext/automations/${id}`, { method: "DELETE" });

export interface ExecutionHistoryParams {
  automationId?: number;
  statuses?: readonly AutomationExecutionStatus[];
  fromDate?: string;
  throughDate?: string;
  limit?: number;
  cursor?: string | null;
}

export function listAutomationExecutions(params: ExecutionHistoryParams = {}, signal?: AbortSignal) {
  const query = buildExecutionHistoryQuery({
    automationId: params.automationId,
    statuses: params.statuses ?? [],
    fromDate: params.fromDate ?? "",
    throughDate: params.throughDate ?? "",
    cursor: params.cursor,
    limit: params.limit,
  });
  return apiRequest<unknown>(`/api/ext/automations/executions?${query}`, { signal }).then((value) => {
    if (!isExecutionHistory(value)) throw new Error("The server returned an unexpected history response.");
    return value;
  });
}

export const getAutomationExecution = (automationId: number, executionId: string, signal?: AbortSignal) =>
  apiRequest<unknown>(
    `/api/ext/automations/${automationId}/executions/${encodeURIComponent(executionId)}`,
    { signal },
  ).then((value) => {
    if (!isExecutionDetail(value)) throw new Error("The server returned an unexpected execution response.");
    return value;
  });

export const listAutomationExecutionAttempts = (automationId: number, executionId: string, signal?: AbortSignal) =>
  apiRequest<unknown>(
    `/api/ext/automations/${automationId}/executions/${encodeURIComponent(executionId)}/attempts`,
    { signal },
  ).then((value) => {
    if (!isExecutionAttempts(value)) throw new Error("The server returned an unexpected attempts response.");
    return [...value].sort((left, right) => left.attempt_number - right.attempt_number);
  });

export const cancelAutomationExecution = (automationId: number, executionId: string) =>
  apiRequest<AutomationExecutionDetail>(
    `/api/ext/automations/${automationId}/executions/${encodeURIComponent(executionId)}/cancel`,
    { method: "POST" },
  );

export function retryAutomationExecution(automationId: number, executionId: string, idempotencyKey: string) {
  return apiRequestWithMetadata<unknown>(
    `/api/ext/automations/${automationId}/executions/${encodeURIComponent(executionId)}/retry`,
    { method: "POST", headers: { "Idempotency-Key": idempotencyKey } },
  ).then((result) => {
    if (!isAcceptedExecution(result.data)) throw new Error("The server returned an unexpected retry response.");
    return { ...result, data: result.data as AutomationExecutionAccepted };
  });
}

export function enqueueAutomationExecution(automationId: number, idempotencyKey: string) {
  return apiRequestWithMetadata<unknown>(
    `/api/ext/automations/${automationId}/executions`,
    { method: "POST", headers: { "Idempotency-Key": idempotencyKey } },
  ).then((result) => {
    if (!isAcceptedExecution(result.data)) throw new Error("The server returned an unexpected enqueue response.");
    return { ...result, data: result.data as AutomationExecutionAccepted };
  });
}

// Settings
export const getSettings = () => apiRequest<UserSettings>("/api/ext/settings");
export const patchSettings = (input: Partial<UserSettings>) =>
  apiRequest<UserSettings>("/api/ext/settings", {
    method: "PATCH",
    body: JSON.stringify(input),
  });
export const exportWorkspaceJson = () => apiRequest<Record<string, unknown>>("/api/ext/settings/export");

// Profile (identity and personal details are always scoped by the authenticated session).
export const getProfile = () => apiRequest<UserProfile>("/api/ext/profile");
export const patchProfile = (input: Partial<Pick<UserProfile, "display_name" | "username" | "bio" | "language_code" | "timezone" | "country_code" | "date_format" | "time_format">>) =>
  apiRequest<UserProfile>("/api/ext/profile", { method: "PATCH", body: JSON.stringify(input) });
export const uploadProfileAvatar = (file: File) => {
  const body = new FormData();
  body.append("image", file);
  return apiRequest<UserProfile>("/api/profile/avatar", { method: "PUT", body });
};
export const deleteProfileAvatar = () => apiRequest<void>("/api/profile/avatar", { method: "DELETE" });
