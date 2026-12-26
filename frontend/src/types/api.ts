export interface User {
  id: number;
  email: string;
}

export interface Memory {
  id: number;
  title: string;
  content: string;
  category: string;
  created_at: string;
  is_archived: boolean;
}

export interface MemoryCreateInput {
  title: string;
  content: string;
  category: string;
}

export interface MemoryUpdateInput {
  title: string;
  content: string;
  category: string;
}

export interface MemoryPatchInput {
  title?: string;
  content?: string;
  category?: string;
  is_archived?: boolean;
}

export interface MemoryDeleteResponse {
  message: string;
  id: number;
}

export interface MemoryListParams {
  skip?: number;
  limit?: number;
  category?: string;
  is_archived?: boolean;
}

export interface SessionResponse {
  authenticated: boolean;
  user: User | null;
}

export interface FastAPIValidationIssue {
  loc: Array<string | number>;
  msg: string;
  type: string;
}

// ---------- Knowledge ----------

export interface KnowledgeCollection {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeCollectionInput {
  name: string;
  description?: string | null;
}

export interface KnowledgeEntry {
  id: number;
  collection_id: number | null;
  title: string;
  topic: string | null;
  content: string;
  source_url: string | null;
  source_label: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeEntryInput {
  title: string;
  content: string;
  collection_id?: number | null;
  topic?: string | null;
  source_url?: string | null;
  source_label?: string | null;
}

export interface KnowledgeEntryListParams {
  skip?: number;
  limit?: number;
  collection_id?: number;
  topic?: string;
  q?: string;
}

// ---------- Goals & Tasks ----------

export type GoalStatus = "active" | "completed" | "paused";
export type TaskStatus = "todo" | "in_progress" | "review" | "done";
export type TaskPriority = "low" | "medium" | "high";

export interface Goal {
  id: number;
  title: string;
  description: string | null;
  status: GoalStatus;
  target_date: string | null;
  progress: number;
  created_at: string;
  updated_at: string;
}

export interface GoalInput {
  title: string;
  description?: string | null;
  status?: GoalStatus;
  target_date?: string | null;
  progress?: number;
}

export interface Task {
  id: number;
  goal_id: number | null;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  due_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskInput {
  title: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  due_date?: string | null;
  goal_id?: number | null;
}

export interface TaskListParams {
  skip?: number;
  limit?: number;
  status?: TaskStatus;
  priority?: TaskPriority;
  goal_id?: number;
}

// ---------- Activity ----------

export type ActivityModule =
  | "memory"
  | "knowledge"
  | "tasks"
  | "goals"
  | "studio"
  | "research"
  | "learning"
  | "integrations"
  | "automations"
  | "settings";
export type ActivityAction =
  | "created"
  | "updated"
  | "archived"
  | "restored"
  | "deleted"
  | "completed";

export interface ActivityEvent {
  id: number;
  module: ActivityModule;
  action: ActivityAction;
  entity_type: string;
  entity_id: number | null;
  summary: string;
  created_at: string;
}

export interface ActivityListParams {
  skip?: number;
  limit?: number;
  module?: ActivityModule;
  action?: ActivityAction;
}

// ---------- AI Workspace (UI foundation types — no live backend) ----------

export type AiRole = "user" | "assistant" | "system";

export interface AiContextRef {
  kind: "memory" | "knowledge" | "goal" | "task";
  id: number;
  label: string;
}

export interface AiMessage {
  id: string;
  role: AiRole;
  content: string;
  createdAt: string;
  contextRefs?: AiContextRef[];
}

export interface AiConversation {
  id: string;
  title: string;
  updatedAt: string;
  messages: AiMessage[];
  attachedContext: AiContextRef[];
}

// ---------- Studio ----------

export type StudioTemplate = "blank" | "flowchart" | "mind_map" | "architecture" | "process";
export type StudioNodeType = "text" | "sticky" | "process" | "decision" | "terminal" | "group";

export interface StudioNodeData extends Record<string, unknown> {
  label: string;
  subtitle?: string;
}

export interface StudioCanvasNode {
  id: string;
  type: StudioNodeType;
  position: { x: number; y: number };
  data: StudioNodeData;
  width?: number;
  height?: number;
  style?: Record<string, string | number>;
}

export interface StudioCanvasEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
  type?: string;
  animated?: boolean;
}

export interface StudioCanvasDocument {
  nodes: StudioCanvasNode[];
  edges: StudioCanvasEdge[];
  viewport: { x: number; y: number; zoom: number };
}

export interface StudioWorkspaceSummary {
  id: number;
  name: string;
  description: string | null;
  template: StudioTemplate;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface StudioWorkspaceDetail extends StudioWorkspaceSummary {
  canvas_data: StudioCanvasDocument;
}

export interface StudioWorkspaceCreateInput {
  name: string;
  description?: string | null;
  template: StudioTemplate;
  canvas_data?: StudioCanvasDocument;
}

// ---------- Phase 5: Research, Learning, Integrations, Automations, Settings ----------

export type ResearchStatus = "active" | "paused" | "completed" | "archived";
export type ResearchSourceType = "article" | "paper" | "book" | "video" | "dataset" | "other";

export interface ResearchSource {
  id: number;
  project_id: number;
  title: string;
  url: string | null;
  author: string | null;
  source_type: ResearchSourceType;
  notes: string | null;
  created_at: string;
}

export interface ResearchProjectSummary {
  id: number;
  title: string;
  question: string | null;
  notes: string | null;
  status: ResearchStatus;
  progress: number;
  knowledge_collection_id: number | null;
  memory_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchProjectDetail extends ResearchProjectSummary {
  sources: ResearchSource[];
}

export type LearningStatus = "active" | "completed" | "paused";

export interface LearningLesson {
  id: number;
  path_id: number;
  title: string;
  notes: string | null;
  is_completed: boolean;
  position: number;
  study_minutes: number;
  knowledge_entry_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface LearningPath {
  id: number;
  title: string;
  topic: string | null;
  description: string | null;
  status: LearningStatus;
  goal_id: number | null;
  created_at: string;
  updated_at: string;
  lessons: LearningLesson[];
}

export interface IntegrationCatalogItem {
  provider_key: string;
  name: string;
  category: string;
  description: string;
  permissions: string[];
  status: "not_connected" | "coming_soon";
  is_pinned: boolean;
  notes: string | null;
}

export type AutomationTrigger =
  | "manual"
  | "memory_created"
  | "task_completed"
  | "knowledge_created"
  | "schedule_planned";
export type AutomationAction = "create_task" | "record_activity" | "notify_planned";

export interface AutomationItem {
  id: number;
  name: string;
  description: string | null;
  trigger_type: AutomationTrigger;
  action_type: AutomationAction;
  action_label: string | null;
  is_enabled: boolean;
  last_status: string | null;
  last_run_at: string | null;
  created_at: string;
  updated_at: string;
}

export type AppearanceMode = "dark" | "light" | "system";

export interface UserSettings {
  display_name: string | null;
  appearance: AppearanceMode;
  notify_tasks: boolean;
  notify_automations: boolean;
  memory_auto_context: boolean;
  privacy_note: string | null;
  updated_at: string | null;
}
