import type { NavItem } from "@/types/navigation";

export const NAV_ITEMS: readonly NavItem[] = [
  // Primary application areas (8)
  {
    label: "Home",
    href: "/home",
    icon: "home",
    group: "primary",
    description: "A personal overview of current tasks, goals, saved knowledge, memories, and recent activity.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "AI Workspace",
    href: "/ai-workspace",
    icon: "sparkles",
    group: "primary",
    description: "A workspace for drafting conversations with an AI assistant. Provider-backed responses and access to your saved context are not connected yet.",
    phase: "planned-phase-3",
    phaseLabel: "UI Shell",
  },
  {
    label: "Knowledge",
    href: "/knowledge",
    icon: "book-open",
    group: "primary",
    description: "Organize notes, references, and topics into collections, and keep track of where information came from.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Memory",
    href: "/memory",
    icon: "brain",
    group: "primary",
    description: "Save and manage personal facts and context that you want to keep available in your workspace.",
    phase: "planned-phase-2",
    phaseLabel: "Live",
  },
  {
    label: "Tasks & Goals",
    href: "/tasks-goals",
    icon: "check-square",
    group: "primary",
    description: "Break work into tasks, set priorities and deadlines, and track progress toward longer-term goals.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Studio",
    href: "/studio",
    icon: "compass",
    group: "primary",
    description: "Map ideas and systems on a flexible canvas using flowcharts, mind maps, and architecture diagrams.",
    phase: "planned-phase-4",
    phaseLabel: "Live",
  },
  {
    label: "Activity",
    href: "/activity",
    icon: "activity",
    group: "primary",
    description: "Review a time-ordered record of changes made across your Synapse workspace.",
    phase: "planned-phase-3",
    phaseLabel: "Live",
  },
  {
    label: "Subscriptions",
    href: "/subscriptions",
    icon: "credit-card",
    group: "primary",
    description: "Review Personal and Student beta plans, current entitlements, and request usage.",
    phase: "planned-phase-5",
    phaseLabel: "Beta",
  },
  {
    label: "Settings",
    href: "/settings",
    icon: "settings",
    group: "primary",
    description: "Manage your profile, sign-in options, appearance, preferences, and personal data export.",
    phase: "planned-phase-5",
    phaseLabel: "Live",
  },

  // Extended modules (4)
  {
    label: "Research",
    href: "/research",
    icon: "microscope",
    group: "secondary",
    description: "Organize research questions, project progress, and cited sources. Scholarly search services are not connected yet.",
    phase: "planned-phase-5",
    phaseLabel: "Live",
  },
  {
    label: "Learning",
    href: "/learning",
    icon: "graduation-cap",
    group: "secondary",
    description: "Plan a subject as learning paths and lessons, then record which lessons you have completed.",
    phase: "planned-phase-5",
    phaseLabel: "Live",
  },
  {
    label: "Integrations",
    href: "/integrations",
    icon: "blocks",
    group: "secondary",
    description: "Review available integration plans and save catalog preferences. Third-party accounts are not connected yet.",
    phase: "planned-phase-5",
    phaseLabel: "Live",
  },
  {
    label: "Automations",
    href: "/automations",
    icon: "workflow",
    group: "secondary",
    description: "Create safe rules that can run manually and review their execution history. Scheduled triggers are not available yet.",
    phase: "planned-phase-5",
    phaseLabel: "Live",
  },
] as const;

export const PRIMARY_NAV_ITEMS = NAV_ITEMS.filter((item) => item.group === "primary");
export const SECONDARY_NAV_ITEMS = NAV_ITEMS.filter((item) => item.group === "secondary");

export function getNavItemByHref(href: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => item.href === href);
}
