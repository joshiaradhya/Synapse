import type { Metadata } from "next";
import { ResearchWorkspace } from "@/features/research/research-workspace";

export const metadata: Metadata = { title: "Research" };

export default function ResearchPage() {
  return <ResearchWorkspace />;
}
