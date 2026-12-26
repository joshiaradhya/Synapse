import { apiRequest } from "@/lib/api-client";
import type {
  AutomationAction,
  AutomationItem,
  AutomationTrigger,
  IntegrationCatalogItem,
  LearningLesson,
  LearningPath,
  ResearchProjectDetail,
  ResearchProjectSummary,
  ResearchSource,
  ResearchSourceType,
  ResearchStatus,
  UserSettings,
} from "@/types/api";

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

// Automations
export const listAutomations = () => apiRequest<AutomationItem[]>("/api/ext/automations");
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

// Settings
export const getSettings = () => apiRequest<UserSettings>("/api/ext/settings");
export const patchSettings = (input: Partial<UserSettings>) =>
  apiRequest<UserSettings>("/api/ext/settings", {
    method: "PATCH",
    body: JSON.stringify(input),
  });
export const exportWorkspaceJson = () => apiRequest<Record<string, unknown>>("/api/ext/settings/export");
