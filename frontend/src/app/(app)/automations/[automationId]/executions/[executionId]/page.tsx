import type { Metadata } from "next";
import { ExecutionDetailWorkspace } from "@/features/automations/execution-detail-workspace";

export const metadata: Metadata = { title: "Automation execution" };

export default async function AutomationExecutionPage({
  params,
}: {
  params: Promise<{ automationId: string; executionId: string }>;
}) {
  const { automationId, executionId } = await params;
  const parsedAutomationId = /^\d+$/.test(automationId) ? Number(automationId) : 0;
  const validExecutionId = /^[1-9]\d{0,18}$/.test(executionId) ? executionId : "invalid";
  return <ExecutionDetailWorkspace automationId={parsedAutomationId} executionId={validExecutionId} />;
}
