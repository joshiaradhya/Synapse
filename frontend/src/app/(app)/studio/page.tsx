import type { Metadata } from "next";
import { StudioWorkspaceView } from "@/features/studio/studio-workspace";

export const metadata: Metadata = { title: "Studio" };

export default function StudioPage() {
  return <StudioWorkspaceView />;
}
