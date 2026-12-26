import type { Metadata } from "next";
import { AutomationsWorkspace } from "@/features/automations/automations-workspace";

export const metadata: Metadata = { title: "Automations" };

export default function AutomationsPage() {
  return <AutomationsWorkspace />;
}
