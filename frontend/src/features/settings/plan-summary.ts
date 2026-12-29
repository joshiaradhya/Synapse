import type { AiUsageSummary } from "@/types/api";

export interface AiPlanSummary {
  planLabel: string;
  expiryLabel: string | null;
  statusLabel: string;
}

/** Map backend effective plan + Student lifecycle status to unambiguous UI copy. */
export function describeAiPlan(usage: Pick<AiUsageSummary, "plan" | "subscription_status" | "subscription_expires_at">): AiPlanSummary {
  const formattedExpiry = usage.subscription_expires_at
    ? new Date(usage.subscription_expires_at).toLocaleDateString()
    : null;

  if (usage.plan === "student" && usage.subscription_status === "active") {
    return {
      planLabel: "Student",
      expiryLabel: formattedExpiry ? `ends ${formattedExpiry}` : null,
      statusLabel: "Active Student access",
    };
  }

  if (usage.subscription_status === "expired") {
    return {
      planLabel: "Personal (free)",
      expiryLabel: null,
      statusLabel: formattedExpiry
        ? `Personal active (prior Student access expired on ${formattedExpiry})`
        : "Personal active (prior Student access expired)",
    };
  }

  if (usage.subscription_status === "revoked") {
    return {
      planLabel: "Personal (free)",
      expiryLabel: null,
      statusLabel: "Personal active (prior Student access revoked)",
    };
  }

  return {
    planLabel: "Personal (free)",
    expiryLabel: null,
    statusLabel: "Active",
  };
}
