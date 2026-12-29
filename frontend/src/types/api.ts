export interface User {
  id: number;
  email: string;
  initial_api_key?: string | null;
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

export interface AuthSession {
  id: string;
  created_at: string;
  expires_at: string;
  current: boolean;
}

export interface AuthSessionList {
  items: AuthSession[];
}

export interface NotificationItem {
  id: number;
  event_type: "task.completed" | "automation.succeeded" | "automation.failed" | "automation.cancelled";
  title: string;
  summary: string;
  target_path: string;
  created_at: string;
  read_at: string | null;
}

export interface NotificationList {
  items: NotificationItem[];
  unread_count: number;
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

// ---------- AI Workspace (browser contract; provider execution is server-side) ----------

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

export interface AiChatResponse {
  conversation_id: string;
  content: string;
  model: string;
  retrieval_mode: "none" | "lexical" | "semantic" | "hybrid";
  context_sources: Array<{
    memory_id: string;
    memory_kind: string;
    provenance: string;
    confidence: number;
    score: number;
  }>;
  context_chars: number;
  pending_tool_approvals: AiToolApproval[];
  tool_warning: string | null;
}

export interface AiToolApproval {
  approval_id: number;
  connection_name: string;
  tool_name: string;
  status: "pending" | "running";
  arguments: Record<string, unknown> | null;
  expires_at?: string;
  started_at?: string;
  reconcile_after?: string;
}

export interface AiToolExecutionResult {
  approval_id: number;
  status: "completed" | "failed";
  is_error: boolean;
  conversation_id?: string | null;
  content?: string;
  structured_content?: unknown;
  assistant_content?: string | null;
  pending_tool_approvals?: AiToolApproval[];
  continuation_warning?: string | null;
}

export interface AiProviderStatus {
  chat_configured: boolean;
  embeddings_configured: boolean;
}

export interface DeveloperApiKeyStatus {
  active: boolean;
  key_prefix: string | null;
  created_at: string | null;
  expires_at: string | null;
  plan: "personal" | "student";
}

export interface CreatedDeveloperApiKey {
  api_key: string;
  key_prefix: string;
  created_at: string;
  expires_at: string;
  shown_once: true;
}

export interface AiUsageSummary {
  plan: "personal" | "student";
  subscription_status: "active" | "expired" | "revoked";
  subscription_expires_at: string | null;
  requests_last_minute: number;
  requests_per_minute_limit: number;
  requests_today: number;
  daily_request_limit: number;
  requests_this_month: number;
  monthly_request_limit: number;
  active_requests: number;
  concurrent_request_limit: number;
}

export interface AiPlanCatalogItem {
  plan: "personal" | "student";
  name: string;
  billing_model: "free" | "paid_beta_unavailable";
  verification_required: boolean;
  requests_per_minute_limit: number;
  daily_request_limit: number;
  monthly_request_limit: number;
  concurrent_request_limit: number;
}

export interface AiPlanCatalog {
  beta: boolean;
  self_service_upgrades_enabled: boolean;
  plans: AiPlanCatalogItem[];
  future_plans: string[];
}

export interface McpConnectionSummary {
  id: number;
  name: string;
  server_url: string;
  status: "pending" | "connected" | "disconnected" | "error";
  created_at: string;
}

export interface McpConnectionCreateResult extends McpConnectionSummary {
  authorization_url: string;
}

export interface McpDisconnectResult {
  status: "disconnected";
  provider_revocation: "confirmed" | "unconfirmed";
}

export interface McpToolSummary {
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  policy: "allow" | "deny";
  approval_required: boolean;
}

export interface McpCapabilitySummary {
  resources: Array<{ name: string; description: string; mime_type: string }>;
  prompts: Array<{ name: string; description: string; arguments: Array<{ name: string; description: string; required: boolean }> }>;
}

export interface McpToolExecutionSummary {
  id: number;
  tool_name: string;
  status: "completed" | "failed";
  error_category: string | null;
  started_at: string;
  finished_at: string | null;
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

export interface RetrievalStrategyWeights {
  lexical: number;
  semantic: number;
  confidence: number;
  importance: number;
  recency: number;
}

export interface EvaluationDataset {
  id: number;
  name: string;
  task_type: "retrieval";
  version: number;
  cases: Array<{ query: string; relevant_memory_ids: number[] }>;
  created_at: string;
  updated_at: string;
}

export interface EvaluationRun {
  id: number;
  dataset_id: number;
  dataset_version: number;
  baseline_version: string;
  candidate_version: string;
  metrics: {
    baseline: Record<string, number>;
    candidate: Record<string, number>;
    delta: Record<string, number>;
    candidate_weights: RetrievalStrategyWeights;
    retrieval_mode: "lexical" | "semantic" | "hybrid";
    confidence_assessment?: {
      kind: "heuristic_evidence_grade";
      grade: "limited" | "moderate" | "broader";
      case_count: number;
      label_count: number;
      calibrated_probability: false;
      limitations: string;
    };
    impact_assessment?: {
      scope: string;
      measured_metric_deltas: Record<string, number>;
      duplicate_rate_delta: number;
      regression_screen: "non_regressing" | "regression_detected";
      operational_risk: string;
      reversibility: string;
    };
  };
  status: "completed" | "failed";
  created_at: string;
}

export interface RetrievalStrategyVersion {
  version_id: number | null;
  version: number | null;
  weights: RetrievalStrategyWeights;
  source_proposal_id: number | null;
  baseline: boolean;
  mode: "lexical" | "semantic" | "hybrid";
  active?: boolean;
}

export interface LearningProposal {
  id: number;
  target_type: string;
  candidate_version: string;
  reason: string;
  status: "proposed" | "approved" | "rejected" | "withdrawn";
  evaluation_run_id: number | null;
}

export interface RecurringLearningPattern {
  signal_type: string;
  signal_key: string;
  suggested_interpretation: string;
  evidence_count: number;
  confidence: number;
  confirmation_required: true;
  changes_runtime_behavior: false;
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

export type AutomationExecutionStatus =
  | "queued"
  | "running"
  | "retrying"
  | "succeeded"
  | "failed"
  | "cancelled";

export type AutomationAttemptStatus =
  | "running"
  | "succeeded"
  | "retrying"
  | "failed"
  | "abandoned";

export interface AutomationExecutionListItem {
  execution_id: string;
  automation_id: number;
  status: AutomationExecutionStatus;
  trigger_type: string;
  definition_version: number;
  run_sequence: number;
  triggered_at: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  attempt_count: number;
  max_attempts: number;
  retry_of_execution_id: string | null;
  error_category: string | null;
  error_summary: string | null;
}

export interface AutomationExecutionDetail extends AutomationExecutionListItem {
  available_at: string;
  automation_name_snapshot: string | null;
  action_snapshot: Record<string, string> | null;
  result_summary: Record<string, string> | null;
  retry_execution_id: string | null;
}

export interface AutomationExecutionHistory {
  items: AutomationExecutionListItem[];
  next_cursor: string | null;
}

export interface AutomationExecutionAttempt {
  attempt_id: string;
  attempt_number: number;
  status: AutomationAttemptStatus;
  started_at: string;
  finished_at: string | null;
  error_category: string | null;
  error_summary: string | null;
  result_summary: Record<string, string> | null;
}

export interface AutomationExecutionAccepted {
  execution_id: string;
  automation_id: number;
  status: AutomationExecutionStatus;
  trigger_type: "manual";
  definition_version: number;
  triggered_at: string;
  created_at: string;
  available_at: string;
  attempt_count: number;
  max_attempts: number;
}

export type AppearanceMode = "dark" | "light" | "system";
export type SettingsDensity = "comfortable" | "compact";
export type SettingsAccent = "violet" | "blue" | "teal" | "amber";
export type SettingsLandingPage = "home" | "tasks-goals" | "research" | "learning" | "automations";

export interface UserSettings {
  display_name: string | null;
  appearance: AppearanceMode;
  notify_tasks: boolean;
  notify_automations: boolean;
  memory_auto_context: boolean;
  privacy_note: string | null;
  default_landing_page: SettingsLandingPage;
  density: SettingsDensity;
  accent_color: SettingsAccent;
  font_scale: 90 | 100 | 110 | 125;
  reduced_motion: boolean;
  high_contrast: boolean;
  updated_at: string | null;
}

export interface UserProfile {
  email: string;
  display_name: string | null;
  username: string | null;
  bio: string | null;
  language_code: string;
  timezone: string;
  country_code: string | null;
  date_format: "locale" | "mdy" | "dmy" | "ymd";
  time_format: "12h" | "24h";
  account_created_at: string;
  account_status: "active";
  google_connected: boolean;
  avatar_url: string | null;
  avatar_updated_at: string | null;
  updated_at: string | null;
}
