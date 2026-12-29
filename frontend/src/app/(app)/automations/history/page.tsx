import type { Metadata } from "next";
import { ExecutionHistoryWorkspace } from "@/features/automations/execution-history-workspace";

export const metadata: Metadata = { title: "Execution history" };

export default async function ExecutionHistoryPage({
  searchParams,
}: {
  searchParams: Promise<{ automation_id?: string }>;
}) {
  const params = await searchParams;
  const rawAutomationId = params.automation_id;
  const parsed = rawAutomationId && /^\d+$/.test(rawAutomationId) ? Number(rawAutomationId) : undefined;
  const initialAutomationId = parsed && Number.isSafeInteger(parsed) && parsed > 0 ? parsed : undefined;
  return <ExecutionHistoryWorkspace initialAutomationId={initialAutomationId} />;
}
