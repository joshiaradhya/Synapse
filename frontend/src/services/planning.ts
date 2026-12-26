import { apiRequest } from "@/lib/api-client";
import type { Goal, GoalInput, GoalStatus, Task, TaskInput, TaskListParams } from "@/types/api";

export async function listGoals(status?: GoalStatus): Promise<Goal[]> {
  const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiRequest<Goal[]>(`/api/goals${suffix}`, { method: "GET" });
}

export async function createGoal(input: GoalInput): Promise<Goal> {
  return apiRequest<Goal>("/api/goals", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function patchGoal(id: number, input: Partial<GoalInput>): Promise<Goal> {
  return apiRequest<Goal>(`/api/goals/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteGoal(id: number): Promise<void> {
  await apiRequest(`/api/goals/${id}`, { method: "DELETE" });
}

export async function listTasks(params: TaskListParams = {}): Promise<Task[]> {
  const query = new URLSearchParams();
  if (params.skip !== undefined) query.set("skip", String(params.skip));
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.status) query.set("status", params.status);
  if (params.priority) query.set("priority", params.priority);
  if (params.goal_id !== undefined) query.set("goal_id", String(params.goal_id));
  const suffix = query.toString();
  return apiRequest<Task[]>(suffix ? `/api/tasks?${suffix}` : "/api/tasks", { method: "GET" });
}

export async function createTask(input: TaskInput): Promise<Task> {
  return apiRequest<Task>("/api/tasks", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function patchTask(id: number, input: Partial<TaskInput>): Promise<Task> {
  return apiRequest<Task>(`/api/tasks/${id}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function deleteTask(id: number): Promise<void> {
  await apiRequest(`/api/tasks/${id}`, { method: "DELETE" });
}
