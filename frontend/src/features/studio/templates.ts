import type { StudioCanvasDocument, StudioTemplate } from "@/types/api";

export interface TemplateOption {
  id: StudioTemplate;
  label: string;
  description: string;
  build: () => StudioCanvasDocument;
}

export const STUDIO_TEMPLATES: readonly TemplateOption[] = [
  {
    id: "blank",
    label: "Blank canvas",
    description: "Start from an open infinite canvas.",
    build: () => ({
      nodes: [],
      edges: [],
      viewport: { x: 0, y: 0, zoom: 1 },
    }),
  },
  {
    id: "flowchart",
    label: "Flowchart",
    description: "Decision flow with start, process, branch, and end nodes.",
    build: () => ({
      nodes: [
        { id: "start", type: "terminal", position: { x: 260, y: 40 }, data: { label: "Start" } },
        { id: "step1", type: "process", position: { x: 230, y: 150 }, data: { label: "Capture Idea", subtitle: "Raw note or goal" } },
        { id: "check", type: "decision", position: { x: 230, y: 275 }, data: { label: "Actionable?" } },
        { id: "task", type: "process", position: { x: 40, y: 410 }, data: { label: "Create Task", subtitle: "Link to Goal" } },
        { id: "memory", type: "sticky", position: { x: 420, y: 410 }, data: { label: "Store in Memory" } },
        { id: "end", type: "terminal", position: { x: 260, y: 540 }, data: { label: "Complete" } },
      ],
      edges: [
        { id: "e1", source: "start", target: "step1" },
        { id: "e2", source: "step1", target: "check" },
        { id: "e3", source: "check", target: "task", label: "Yes" },
        { id: "e4", source: "check", target: "memory", label: "Reference" },
        { id: "e5", source: "task", target: "end" },
        { id: "e6", source: "memory", target: "end" },
      ],
      viewport: { x: 0, y: 0, zoom: 0.9 },
    }),
  },
  {
    id: "mind_map",
    label: "Mind map",
    description: "Central concept branching into connected ideas.",
    build: () => ({
      nodes: [
        { id: "core", type: "terminal", position: { x: 300, y: 220 }, data: { label: "Central Topic" } },
        { id: "b1", type: "process", position: { x: 40, y: 90 }, data: { label: "Research" } },
        { id: "b2", type: "process", position: { x: 540, y: 90 }, data: { label: "Architecture" } },
        { id: "b3", type: "sticky", position: { x: 40, y: 340 }, data: { label: "Open Questions" } },
        { id: "b4", type: "sticky", position: { x: 540, y: 340 }, data: { label: "Next Actions" } },
      ],
      edges: [
        { id: "m1", source: "core", target: "b1" },
        { id: "m2", source: "core", target: "b2" },
        { id: "m3", source: "core", target: "b3" },
        { id: "m4", source: "core", target: "b4" },
      ],
      viewport: { x: 0, y: 0, zoom: 0.95 },
    }),
  },
  {
    id: "architecture",
    label: "System architecture",
    description: "Web client, BFF layer, FastAPI backend, and PostgreSQL.",
    build: () => ({
      nodes: [
        { id: "grp", type: "group", position: { x: 20, y: 20 }, width: 760, height: 320, data: { label: "Synapse Modular Monolith" } },
        { id: "ui", type: "process", position: { x: 50, y: 120 }, data: { label: "Next.js App", subtitle: "React + TypeScript" } },
        { id: "bff", type: "process", position: { x: 245, y: 120 }, data: { label: "BFF Route Layer", subtitle: "HttpOnly Cookie + CSRF" } },
        { id: "api", type: "process", position: { x: 445, y: 120 }, data: { label: "FastAPI Service", subtitle: "JWT + SQLAlchemy" } },
        { id: "db", type: "process", position: { x: 625, y: 120 }, data: { label: "PostgreSQL 17", subtitle: "Users, Memory, Studio" } },
        { id: "note", type: "sticky", position: { x: 445, y: 240 }, data: { label: "Future: pgvector & Redis" } },
      ],
      edges: [
        { id: "a1", source: "ui", target: "bff", label: "Cookie" },
        { id: "a2", source: "bff", target: "api", label: "Bearer JWT" },
        { id: "a3", source: "api", target: "db", label: "SQL" },
      ],
      viewport: { x: 0, y: 0, zoom: 0.95 },
    }),
  },
  {
    id: "process",
    label: "Process diagram",
    description: "Sequential workflow stages from input to outcome.",
    build: () => ({
      nodes: [
        { id: "p1", type: "terminal", position: { x: 40, y: 180 }, data: { label: "Think" } },
        { id: "p2", type: "process", position: { x: 220, y: 170 }, data: { label: "Learn", subtitle: "Structured Knowledge" } },
        { id: "p3", type: "process", position: { x: 420, y: 170 }, data: { label: "Remember", subtitle: "Persistent Memory" } },
        { id: "p4", type: "terminal", position: { x: 620, y: 180 }, data: { label: "Execute" } },
      ],
      edges: [
        { id: "pr1", source: "p1", target: "p2" },
        { id: "pr2", source: "p2", target: "p3" },
        { id: "pr3", source: "p3", target: "p4" },
      ],
      viewport: { x: 0, y: 0, zoom: 0.95 },
    }),
  },
];

export function getTemplateDocument(template: StudioTemplate): StudioCanvasDocument {
  const found = STUDIO_TEMPLATES.find((t) => t.id === template);
  return found ? found.build() : { nodes: [], edges: [], viewport: { x: 0, y: 0, zoom: 1 } };
}
