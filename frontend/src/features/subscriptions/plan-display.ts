import type { AiPlanCatalogItem, AiUsageSummary } from "@/types/api";

export interface PlanDisplayMeta {
  isCurrent: boolean;
  badgeLabel: string;
  priceLabel: string;
  availabilityNote: string;
}

/** Derive honest, non-billing display state for each v1 plan card. */
export function getPlanDisplayMeta(
  item: Pick<AiPlanCatalogItem, "plan" | "billing_model" | "verification_required">,
  usage: Pick<AiUsageSummary, "plan" | "subscription_status">,
): PlanDisplayMeta {
  const isCurrent =
    item.plan === "student"
      ? usage.plan === "student" && usage.subscription_status === "active"
      : usage.plan === "personal";

  if (item.plan === "personal") {
    return {
      isCurrent,
      badgeLabel: isCurrent ? "Current plan" : "Fallback plan",
      priceLabel: "Free",
      availabilityNote: "Default plan for all accounts using the shared server-configured model pool.",
    };
  }

  const verificationText = item.verification_required
    ? "Student verification required."
    : "Available to everyone without student verification.";

  return {
    isCurrent,
    badgeLabel: isCurrent ? "Current plan" : "Unavailable in beta",
    priceLabel: "Low-cost paid (pricing TBD)",
    availabilityNote: `${verificationText} Purchases and self-service upgrades are unavailable during beta; Student access is currently operator-provisioned only.`,
  };
}
