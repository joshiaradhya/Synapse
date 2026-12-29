export type ModuleStatus = "planned-phase-2" | "planned-phase-3" | "planned-phase-4" | "planned-phase-5";

export type NavIconName =
  | "home"
  | "sparkles"
  | "book-open"
  | "brain"
  | "check-square"
  | "compass"
  | "activity"
  | "credit-card"
  | "settings"
  | "microscope"
  | "graduation-cap"
  | "blocks"
  | "workflow";

export interface NavItem {
  label: string;
  href: string;
  icon: NavIconName;
  group: "primary" | "secondary";
  description: string;
  phase: ModuleStatus;
  phaseLabel: string;
}
