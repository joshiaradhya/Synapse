"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, CheckCircle2, Info } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/layout/page-header";
import { describeAiPlan } from "@/features/settings/plan-summary";
import { getPlanDisplayMeta } from "@/features/subscriptions/plan-display";
import { getAiPlanCatalog, getAiUsageSummary } from "@/services/ai";
import type { AiPlanCatalog, AiUsageSummary } from "@/types/api";

function LimitRow({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-outline-variant/60 py-2 text-[13px] last:border-b-0">
      <span className="text-on-surface-variant">{label}</span>
      <span className="font-mono font-medium text-on-surface tabular-nums">{value}</span>
    </div>
  );
}

export function SubscriptionsWorkspace() {
  const [usage, setUsage] = useState<AiUsageSummary | null>(null);
  const [catalog, setCatalog] = useState<AiPlanCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [usageData, catalogData] = await Promise.all([
          getAiUsageSummary(),
          getAiPlanCatalog(),
        ]);
        if (!cancelled) {
          setUsage(usageData);
          setCatalog(catalogData);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load plan and usage information.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; };
  }, []);

  const planSummary = usage ? describeAiPlan(usage) : null;

  return (
    <div className="flex min-w-0 flex-col gap-6">
      <PageHeader
        title="Subscriptions"
        description="Review your current plan entitlement, live AI Gateway request usage, and available beta plans."
        badge={<Badge variant="warning" dot>Beta</Badge>}
      />

      <div
        role="note"
        className="flex items-start gap-2.5 rounded-sm border border-warning-tint/35 bg-warning-tint/10 px-3.5 py-2.5 text-[13px] text-on-surface"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-warning-tint" aria-hidden="true" />
        <p className="leading-[19px]">
          <strong className="font-medium">Synapse is currently in beta.</strong>{" "}
          Purchases, checkout, and self-service upgrades are unavailable. No payment method is collected or processed.
        </p>
      </div>

      {loading ? (
        <p role="status" className="text-[13px] text-on-surface-variant">
          Loading plan and usage details…
        </p>
      ) : null}

      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3.5 py-3 text-[13px] text-error"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {!loading && usage && planSummary ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Current plan &amp; usage</CardTitle>
                <CardDescription>{planSummary.statusLabel}</CardDescription>
              </div>
              <Badge variant={usage.plan === "student" ? "success" : "default"} dot>
                {planSummary.planLabel}
                {planSummary.expiryLabel ? ` · ${planSummary.expiryLabel}` : ""}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-sm border border-outline-variant bg-surface-low p-3">
                <p className="font-mono text-[11px] text-on-surface-variant uppercase">Requests / minute</p>
                <p className="mt-1 font-mono text-[18px] font-medium text-on-surface tabular-nums">
                  {usage.requests_last_minute} / {usage.requests_per_minute_limit}
                </p>
              </div>
              <div className="rounded-sm border border-outline-variant bg-surface-low p-3">
                <p className="font-mono text-[11px] text-on-surface-variant uppercase">Requests today</p>
                <p className="mt-1 font-mono text-[18px] font-medium text-on-surface tabular-nums">
                  {usage.requests_today} / {usage.daily_request_limit}
                </p>
              </div>
              <div className="rounded-sm border border-outline-variant bg-surface-low p-3">
                <p className="font-mono text-[11px] text-on-surface-variant uppercase">Requests this month</p>
                <p className="mt-1 font-mono text-[18px] font-medium text-on-surface tabular-nums">
                  {usage.requests_this_month} / {usage.monthly_request_limit}
                </p>
              </div>
              <div className="rounded-sm border border-outline-variant bg-surface-low p-3">
                <p className="font-mono text-[11px] text-on-surface-variant uppercase">Concurrent requests</p>
                <p className="mt-1 font-mono text-[18px] font-medium text-on-surface tabular-nums">
                  {usage.active_requests} / {usage.concurrent_request_limit}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-outline-variant pt-3 text-[12px] text-on-surface-variant">
              <p>Quotas apply per account across AI Workspace, developer API calls, and semantic/hybrid memory embeddings.</p>
              <Link href="/settings" className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline">
                Manage API key in Settings <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {!loading && catalog && usage ? (
        <section aria-labelledby="beta-plans-heading" className="space-y-3">
          <h2 id="beta-plans-heading" className="font-display text-[22px] font-normal tracking-[-0.01em] text-on-surface">
            Beta plans
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            {catalog.plans.map((plan) => {
              const meta = getPlanDisplayMeta(plan, usage);
              return (
                <Card key={plan.plan} className={meta.isCurrent ? "border-primary/50" : undefined}>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle>{plan.name}</CardTitle>
                      <Badge variant={meta.isCurrent ? "success" : "default"} dot={meta.isCurrent}>
                        {meta.badgeLabel}
                      </Badge>
                    </div>
                    <CardDescription className="text-[15px] font-medium text-on-surface">
                      {meta.priceLabel}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="rounded-sm border border-outline-variant bg-surface-low px-3 py-1">
                      <LimitRow label="Requests per minute" value={plan.requests_per_minute_limit} />
                      <LimitRow label="Requests per day" value={plan.daily_request_limit} />
                      <LimitRow label="Requests per month" value={plan.monthly_request_limit} />
                      <LimitRow label="Concurrent requests" value={plan.concurrent_request_limit} />
                    </div>
                    <ul className="space-y-1.5 text-[13px] text-on-surface-variant">
                      <li className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                        <span>Same server-configured model pool and core Synapse features.</span>
                      </li>
                      <li className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                        <span>{meta.availabilityNote}</span>
                      </li>
                    </ul>
                  </CardContent>
                </Card>
              );
            })}
          </div>
          {catalog.future_plans.length > 0 ? (
            <p className="text-[12px] text-on-surface-variant">
              Future plans ({catalog.future_plans.join(" and ")}) are planned for later releases and are not available in v1.
            </p>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
