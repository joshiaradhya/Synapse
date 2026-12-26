export interface ModuleMeta {
  plannedCapabilities: readonly string[];
  backendStatus: string;
  nextHref?: { label: string; href: string };
}

export const MODULE_META: Record<string, ModuleMeta> = {
  "/ai-workspace": {
    plannedCapabilities: [
      "Persistent conversation threads with clean reading typography",
      "Active context inspector linking memories and knowledge sources",
      "Model and workflow selection once AI backend routing exists",
      "Explicit tool execution confirmations before mutating user data",
    ],
    backendStatus: "No AI chat or model-routing endpoints exist yet in FastAPI. Prepared as a UI shell only.",
    nextHref: { label: "Memory", href: "/memory" },
  },
  "/memory": {
    plannedCapabilities: [
      "Create, view, edit (PUT/PATCH), and delete user-scoped memories",
      "Category filtering and pagination synced to GET /memory/",
      "Archive / unarchive toggle pending approved backend alignment",
      "Search input prepared for future pgvector semantic retrieval",
    ],
    backendStatus:
      "Core CRUD exists at /memory/ with Bearer JWT auth. Phase 2 connects this route through the Next.js BFF using HttpOnly cookies.",
    nextHref: { label: "Home", href: "/home" },
  },
  "/knowledge": {
    plannedCapabilities: [
      "Structured collections, topics, and long-form notes",
      "Library vs. relationship graph view switcher",
      "Source metadata and citation attachments",
      "Search prepared for future hybrid structured + semantic retrieval",
    ],
    backendStatus: "No Knowledge API endpoints exist yet. No fake documents or semantic search are shown.",
    nextHref: { label: "Memory", href: "/memory" },
  },
  "/tasks-goals": {
    plannedCapabilities: [
      "Kanban board (Drafting, In Progress, Review) and list view",
      "Goal tracking linked to concrete tasks and milestones",
      "Priorities, deadlines, and project relationships",
    ],
    backendStatus: "No Tasks or Goals API endpoints exist yet. Persistence awaits a dedicated backend phase.",
    nextHref: { label: "Home", href: "/home" },
  },
  "/studio": {
    plannedCapabilities: [
      "Interactive infinite canvas (nodes, connectors, shapes, sticky notes, text blocks)",
      "Multi-mode workspace: Overview, Flowcharts, Architecture Designer, Mind Maps",
      "Workspace management and JSON-serializable state persistence adapter",
      "PNG and SVG diagram export",
    ],
    backendStatus:
      "No Studio persistence API exists yet. Phase 4 will evaluate and integrate @xyflow/react with an explicit storage adapter.",
    nextHref: { label: "Home", href: "/home" },
  },
  "/activity": {
    plannedCapabilities: [
      "Chronological timeline of actions across Synapse modules",
      "Inspectable execution steps and outcomes for future agent runs",
      "Filtering by module and time range",
    ],
    backendStatus: "No Activity/audit-event API exists yet.",
  },
  "/settings": {
    plannedCapabilities: [
      "Account profile and active session management",
      "Appearance preferences (Dark / Light theme)",
      "Security controls and memory privacy preferences",
      "Future AI provider preferences (no fake billing or subscription UI)",
    ],
    backendStatus:
      "Theme toggle is active client-side, and the signed-in account email (GET /auth/me) plus CSRF-protected Sign out are active in the sidebar. Expanded profile/security settings are planned for Phase 5.",
  },
  "/research": {
    plannedCapabilities: [
      "Active research topics and structured synthesis views",
      "Paper and source library with citation tracking",
      "Research assistant workspace linked to future retrieval pipelines",
    ],
    backendStatus: "No Research API endpoints exist yet. Deferred to Phase 5.",
  },
  "/learning": {
    plannedCapabilities: [
      "Structured personal learning paths",
      "Spaced repetition review cards linked to Knowledge notes",
      "Progress summaries tied to personal goals",
    ],
    backendStatus: "No Learning API endpoints exist yet. Deferred to Phase 5.",
  },
  "/integrations": {
    plannedCapabilities: [
      "External workspace connections (GitHub, Linear, Slack, etc.)",
      "Future MCP server registry and permission controls",
    ],
    backendStatus: "No Integrations or MCP endpoints exist yet. Deferred to Phase 5.",
  },
  "/automations": {
    plannedCapabilities: [
      "Scheduled personal workflows and run history",
      "Human-approval gates for consequential actions",
      "Step-by-step pipeline inspector",
    ],
    backendStatus: "No Automations or background-worker endpoints exist yet. Deferred to Phase 5.",
  },
};
