import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { NavIcon } from "@/components/layout/nav-icon";
import { PageHeader } from "@/components/layout/page-header";
import type { NavItem } from "@/types/navigation";

export interface ModuleFoundationProps {
  item: NavItem;
  plannedCapabilities: readonly string[];
  backendStatus: string;
  nextHref?: { label: string; href: string };
}

export function ModuleFoundation({
  item,
  plannedCapabilities,
  backendStatus,
  nextHref,
}: ModuleFoundationProps) {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={item.label}
        description={item.description}
        badge={
          <Badge variant="warning" dot>
            {item.phaseLabel} planned
          </Badge>
        }
        actions={
          nextHref ? (
            <Link
              href={nextHref.href}
              className="inline-flex h-8 items-center gap-1.5 rounded-sm border border-outline-variant bg-surface-container px-3 text-[13px] font-medium text-on-surface transition-colors duration-100 hover:bg-surface-high"
            >
              <span>{nextHref.label}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          ) : null
        }
      />

      <EmptyState
        icon={<NavIcon name={item.icon} className="h-5 w-5" />}
        title={`${item.label} interface shell ready`}
        description="This page is a starting point for a future feature. It will show live account data and actions after the required service work is available."
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Planned capabilities</CardTitle>
            <CardDescription>Planned ideas for this area of your Synapse workspace.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2 text-[13px] text-on-surface-variant">
              {plannedCapabilities.map((capability) => (
                <li key={capability} className="flex items-start gap-2">
                  <span aria-hidden="true" className="mt-2 h-1 w-1 shrink-0 rounded-full bg-primary" />
                  <span>{capability}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Backend integration status</CardTitle>
            <CardDescription>What this part of Synapse can currently load or save.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-[13px] leading-[20px] text-on-surface-variant">{backendStatus}</p>
            <div className="flex flex-wrap gap-2">
              <Badge variant="default">No mock API data</Badge>
              <Badge variant="secondary" className="font-mono">
                {item.href}
              </Badge>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
