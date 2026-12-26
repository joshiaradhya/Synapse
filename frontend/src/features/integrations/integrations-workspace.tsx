"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Pin, PinOff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import { listIntegrations, patchIntegration } from "@/services/workspace-ext";
import type { IntegrationCatalogItem } from "@/types/api";

export function IntegrationsWorkspace() {
  const [items, setItems] = useState<IntegrationCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listIntegrations()
      .then((rows) => {
        if (!cancelled) setItems(rows);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load integrations.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function togglePin(item: IntegrationCatalogItem) {
    try {
      const updated = await patchIntegration(item.provider_key, { is_pinned: !item.is_pinned });
      setItems((prev) => prev.map((i) => (i.provider_key === item.provider_key ? updated : i)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update preference.");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Integrations"
        description="Extensible integration catalog. No external OAuth credentials are stored and no live third-party connections are active yet."
        badge={<Badge variant="warning" dot>Catalog · Not connected</Badge>}
      />

      {error ? (
        <div role="alert" className="flex items-center gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <Card key={item.provider_key} className="flex flex-col justify-between">
              <CardHeader>
                <div className="mb-1 flex items-center justify-between gap-2">
                  <Badge variant="default">{item.category}</Badge>
                  <Badge variant={item.status === "coming_soon" ? "warning" : "default"} dot>
                    {item.status === "coming_soon" ? "Coming soon" : "Not connected"}
                  </Badge>
                </div>
                <CardTitle>{item.name}</CardTitle>
                <CardDescription>{item.description}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-1">
                  {item.permissions.map((perm) => (
                    <span key={perm} className="rounded-sm bg-surface-container px-1.5 py-0.5 font-mono text-[10px] text-on-surface-variant">
                      {perm}
                    </span>
                  ))}
                </div>
                <div className="flex items-center justify-between border-t border-outline-variant pt-3">
                  <span className="font-mono text-[11px] text-on-surface-variant">OAuth not configured</span>
                  <Button variant="secondary" size="sm" onClick={() => void togglePin(item)}>
                    {item.is_pinned ? <PinOff className="h-3.5 w-3.5" /> : <Pin className="h-3.5 w-3.5" />}
                    <span>{item.is_pinned ? "Unpin" : "Pin"}</span>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
