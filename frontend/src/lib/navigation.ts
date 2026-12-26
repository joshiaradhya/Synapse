import type { NavItem } from "@/types/navigation";

export const NAV_ITEMS: readonly NavItem[] = [
  // Primary application areas (8)
  {
    label: "Home",
    href: "/home",
    icon: "home",
    group: "primary",
    description: "Personal overview, active focus, and recent context across Synapse.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "AI Workspace",
    href: "/ai-workspace",
    icon: "sparkles",
    group: "primary",
    description: "Context-aware threads linked to your personal memory and knowledge.",
    phase: "planned-phase-3",
    phaseLabel: "UI Shell",
  },
  {
    label: "Knowledge",
    href: "/knowledge",
    icon: "book-open",
    group: "primary",
    description: "Structured collections, topics, notes, and source relationships.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Memory",
    href: "/memory",
    icon: "brain",
    group: "primary",
    description: "User-controlled persistent memories backed by the Synapse API.",
    phase: "planned-phase-2",
    phaseLabel: "Live",
  },
  {
    label: "Tasks & Goals",
    href: "/tasks-goals",
    icon: "check-square",
    group: "primary",
    description: "Planning boards, priorities, deadlines, and long-term goals.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Studio",
    href: "/studio",
    icon: "compass",
    group: "primary",
    description: "Interactive infinite canvas for architecture diagrams, flowcharts, and mind maps.",
    phase: "planned-phase-4",
    phaseLabel: "Phase 4",
  },
  {
    label: "Activity",
    href: "/activity",
    icon: "activity",
    group: "primary",
    description: "Chronological timeline of actions, runs, and workspace events.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Settings",
    href: "/settings",
    icon: "settings",
    group: "primary",
    description: "Profile, account security, appearance, and workspace preferences.",
    phase: "planned-phase-5",
    phaseLabel: "Phase 5",
  },

  // Extended modules (4)
  {
    label: "Research",
    href: "/research",
    icon: "microscope",
    group: "secondary",
    description: "Topic exploration, literature synthesis, and citation tracking.",
    phase: "planned-phase-5",
    phaseLabel: "Phase 5",
  },
  {
    label: "Learning",
    href: "/learning",
    icon: "graduation-cap",
    group: "secondary",
    description: "Structured learning paths and spaced repetition workflows.",
    phase: "planned-phase-5",
    phaseLabel: "Phase 5",
  },
  {
    label: "Integrations",
    href: "/integrations",
    icon: "blocks",
    group: "secondary",
    description: "Connected tools, knowledge sources, and future MCP servers.",
    phase: "planned-phase-5",
    phaseLabel: "Phase 5",
  },
  {
    label: "Automations",
    href: "/automations",
    icon: "workflow",
    group: "secondary",
    description: "Scheduled workflows and user-approved background actions.",
    phase: "planned-phase-5",
    phaseLabel: "Phase 5",
  },
] as const;

export const PRIMARY_NAV_ITEMS = NAV_ITEMS.filter((item) => item.group === "primary");
export const SECONDARY_NAV_ITEMS = NAV_ITEMS.filter((item) => item.group === "secondary");

export function getNavItemByHref(href: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => item.href === href);
}
