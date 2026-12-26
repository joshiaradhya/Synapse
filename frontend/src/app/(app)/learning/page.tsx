import type { Metadata } from "next";
import { LearningWorkspace } from "@/features/learning/learning-workspace";

export const metadata: Metadata = { title: "Learning" };

export default function LearningPage() {
  return <LearningWorkspace />;
}
