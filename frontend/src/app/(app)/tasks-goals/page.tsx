import type { Metadata } from "next";
import { TasksGoalsWorkspace } from "@/features/planning/tasks-goals-workspace";

export const metadata: Metadata = { title: "Tasks & Goals" };

export default function TasksGoalsPage() {
  return <TasksGoalsWorkspace />;
}
