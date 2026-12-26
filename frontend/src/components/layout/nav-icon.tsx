import {
  Activity,
  Blocks,
  BookOpen,
  Brain,
  CheckSquare,
  Compass,
  GraduationCap,
  Home,
  Microscope,
  Settings,
  Sparkles,
  Workflow,
  type LucideProps,
} from "lucide-react";
import type { NavIconName } from "@/types/navigation";

const ICONS: Record<NavIconName, React.ComponentType<LucideProps>> = {
  home: Home,
  sparkles: Sparkles,
  "book-open": BookOpen,
  brain: Brain,
  "check-square": CheckSquare,
  compass: Compass,
  activity: Activity,
  settings: Settings,
  microscope: Microscope,
  "graduation-cap": GraduationCap,
  blocks: Blocks,
  workflow: Workflow,
};

export function NavIcon({ name, ...props }: { name: NavIconName } & LucideProps) {
  const Icon = ICONS[name];
  return <Icon aria-hidden="true" {...props} />;
}
