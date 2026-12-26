import type { Metadata } from "next";
import { AiWorkspaceView } from "@/features/ai-workspace/ai-workspace";

export const metadata: Metadata = { title: "AI Workspace" };

export default function AIWorkspacePage() {
  return <AiWorkspaceView />;
}
