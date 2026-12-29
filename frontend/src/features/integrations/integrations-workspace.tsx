"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Pin, PinOff, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader } from "@/components/layout/page-header";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/empty-state";
import {
  listIntegrations, patchIntegration, discoverMcpServers, type McpRegistryListing,
  listMcpConnections, createMcpConnection, listMcpConnectionTools,
  setMcpToolPermission, disconnectMcpConnection, listMcpToolExecutions, listMcpConnectionCapabilities,
} from "@/services/workspace-ext";
import type { IntegrationCatalogItem, McpCapabilitySummary, McpConnectionSummary, McpToolExecutionSummary, McpToolSummary } from "@/types/api";

export function IntegrationsWorkspace() {
  const [items, setItems] = useState<IntegrationCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [registryQuery, setRegistryQuery] = useState("");
  const [registryItems, setRegistryItems] = useState<McpRegistryListing[]>([]);
  const [registryCursor, setRegistryCursor] = useState<string | null>(null);
  const [registryLoading, setRegistryLoading] = useState(false);
  const [registryError, setRegistryError] = useState<string | null>(null);
  const [connections, setConnections] = useState<McpConnectionSummary[]>([]);
  const [connectionName, setConnectionName] = useState("");
  const [connectionUrl, setConnectionUrl] = useState("");
  const [connectionBusy, setConnectionBusy] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [authorizationUrl, setAuthorizationUrl] = useState<string | null>(null);
  const [toolsByConnection, setToolsByConnection] = useState<Record<number, McpToolSummary[]>>({});
  const [executionsByConnection, setExecutionsByConnection] = useState<Record<number, McpToolExecutionSummary[]>>({});
  const [capabilitiesByConnection, setCapabilitiesByConnection] = useState<Record<number, McpCapabilitySummary>>({});
  const [toolBusy, setToolBusy] = useState<number | null>(null);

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

  useEffect(() => {
    let cancelled = false;
    listMcpConnections().then((rows) => {
      if (!cancelled) setConnections(rows);
    }).catch((err) => {
      if (!cancelled) setConnectionError(err instanceof Error ? err.message : "Could not load MCP connections.");
    });
    return () => { cancelled = true; };
  }, []);

  async function connectMcp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (connectionBusy) return;
    setConnectionBusy(true);
    setConnectionError(null);
    setAuthorizationUrl(null);
    try {
      const result = await createMcpConnection({ name: connectionName, server_url: connectionUrl });
      setConnections((previous) => [result, ...previous.filter((item) => item.id !== result.id)]);
      setAuthorizationUrl(result.authorization_url);
      setConnectionName("");
      setConnectionUrl("");
    } catch (err) {
      setConnectionError(err instanceof Error ? err.message : "Could not start MCP authorization.");
    } finally {
      setConnectionBusy(false);
    }
  }

  async function loadConnectionTools(connectionId: number) {
    if (toolBusy !== null) return;
    setToolBusy(connectionId);
    setConnectionError(null);
    try {
      const tools = await listMcpConnectionTools(connectionId);
      setToolsByConnection((previous) => ({ ...previous, [connectionId]: tools }));
      const [executions, capabilities] = await Promise.all([
        listMcpToolExecutions(connectionId), listMcpConnectionCapabilities(connectionId),
      ]);
      setExecutionsByConnection((previous) => ({ ...previous, [connectionId]: executions }));
      setCapabilitiesByConnection((previous) => ({ ...previous, [connectionId]: capabilities }));
    } catch (err) {
      setConnectionError(err instanceof Error ? err.message : "Could not discover MCP tools.");
    } finally {
      setToolBusy(null);
    }
  }

  async function setToolAccess(connectionId: number, toolName: string, allow: boolean) {
    if (toolBusy !== null) return;
    setToolBusy(connectionId);
    setConnectionError(null);
    try {
      const result = await setMcpToolPermission(connectionId, toolName, allow);
      setToolsByConnection((previous) => ({
        ...previous,
        [connectionId]: (previous[connectionId] ?? []).map((tool) => tool.name === toolName
          ? { ...tool, policy: result.policy, approval_required: result.approval_required }
          : tool),
      }));
    } catch (err) {
      setConnectionError(err instanceof Error ? err.message : "Could not save the tool permission.");
    } finally {
      setToolBusy(null);
    }
  }

  async function disconnectMcp(connectionId: number) {
    if (toolBusy !== null) return;
    setToolBusy(connectionId);
    setConnectionError(null);
    try {
      const result = await disconnectMcpConnection(connectionId);
      setConnections((previous) => previous.filter((connection) => connection.id !== connectionId));
      setToolsByConnection((previous) => {
        const next = { ...previous };
        delete next[connectionId];
        return next;
      });
      if (result.provider_revocation === "unconfirmed") {
        setConnectionError("The server disconnected and removed its saved credentials, but the provider did not confirm revocation. Review access in the provider account.");
      }
    } catch (err) {
      setConnectionError(err instanceof Error ? err.message : "Could not disconnect the MCP server.");
    } finally {
      setToolBusy(null);
    }
  }

  async function togglePin(item: IntegrationCatalogItem) {
    try {
      const updated = await patchIntegration(item.provider_key, { is_pinned: !item.is_pinned });
      setItems((prev) => prev.map((i) => (i.provider_key === item.provider_key ? updated : i)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update preference.");
    }
  }

  async function searchRegistry(cursor?: string) {
    if (registryLoading || registryQuery.trim().length < 3) return;
    setRegistryLoading(true);
    setRegistryError(null);
    try {
      const page = await discoverMcpServers(registryQuery.trim(), cursor);
      setRegistryItems((current) => cursor ? [...current, ...page.items] : page.items);
      setRegistryCursor(page.next_cursor);
    } catch (err) {
      setRegistryError(err instanceof Error ? err.message : "Could not search the MCP registry.");
    } finally {
      setRegistryLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Integrations"
        description="Browse the integration catalog or connect an operator-approved MCP server. MCP tools remain denied until you grant them, and sensitive provider tokens stay on the server."
        badge={<Badge variant="warning" dot>Registry metadata is unverified</Badge>}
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

      <section aria-labelledby="mcp-connections-heading" className="min-w-0 space-y-3">
        <div>
          <h2 id="mcp-connections-heading" className="font-display text-xl text-on-surface">Your MCP connections</h2>
          <p className="mt-1 text-sm text-on-surface-variant">Only exact HTTPS hosts configured by the Synapse operator can be connected. OAuth authorization is handled by the MCP SDK; discovered tools start denied.</p>
        </div>
        <form onSubmit={(event) => void connectMcp(event)} className="grid min-w-0 gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_auto]">
          <label className="sr-only" htmlFor="mcp-connection-name">Connection name</label>
          <Input id="mcp-connection-name" value={connectionName} onChange={(event) => setConnectionName(event.target.value)} maxLength={120} placeholder="Connection name" required />
          <label className="sr-only" htmlFor="mcp-connection-url">MCP server URL</label>
          <Input id="mcp-connection-url" type="url" value={connectionUrl} onChange={(event) => setConnectionUrl(event.target.value)} maxLength={2048} placeholder="https://approved.example/mcp" required />
          <Button type="submit" variant="secondary" disabled={connectionBusy || !connectionName.trim() || !connectionUrl.trim()}>{connectionBusy ? "Starting…" : "Connect server"}</Button>
        </form>
        {connectionError ? <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-sm text-error">{connectionError}</div> : null}
        {authorizationUrl ? <p className="rounded-sm border border-outline-variant p-3 text-sm text-on-surface-variant">Continue in the MCP provider’s authorization page: <a className="text-primary underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2" href={authorizationUrl} target="_blank" rel="noopener noreferrer">Authorize this MCP server</a>. The provider controls this destination; review it before continuing.</p> : null}
        {connections.length ? <div className="grid min-w-0 gap-3 lg:grid-cols-2">{connections.map((connection) => {
          const capabilities = capabilitiesByConnection[connection.id];
          return <Card key={connection.id} className="min-w-0">
            <CardHeader>
              <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
                <CardTitle className="break-words">{connection.name}</CardTitle>
                <Badge variant={connection.status === "connected" ? "success" : "warning"} dot>{connection.status}</Badge>
              </div>
              <CardDescription className="break-all">{connection.server_url}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" disabled={toolBusy !== null || connection.status !== "connected"} onClick={() => void loadConnectionTools(connection.id)}>{toolBusy === connection.id ? "Loading…" : "Discover tools"}</Button>
                <Button size="sm" variant="ghost" disabled={toolBusy !== null} onClick={() => void disconnectMcp(connection.id)}>Disconnect</Button>
              </div>
              {(toolsByConnection[connection.id] ?? []).length ? <ul className="space-y-2 border-t border-outline-variant pt-3">{(toolsByConnection[connection.id] ?? []).map((tool) => (
                <li key={tool.name} className="min-w-0 rounded-sm bg-surface-container p-3">
                  <p className="break-words font-mono text-xs text-on-surface">{tool.name}</p>
                  <p className="mt-1 break-words text-xs text-on-surface-variant">{tool.description || "No description provided by server."}</p>
                  <p className="mt-1 text-xs text-on-surface-variant">{tool.policy === "allow" ? "Allowed" : "Denied"} · approval required</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button size="sm" variant="secondary" disabled={toolBusy !== null || tool.policy === "allow"} onClick={() => void setToolAccess(connection.id, tool.name, true)}>Allow with approval</Button>
                    <Button size="sm" variant="ghost" disabled={toolBusy !== null || tool.policy === "deny"} onClick={() => void setToolAccess(connection.id, tool.name, false)}>Revoke</Button>
                  </div>
                </li>
              ))}</ul> : null}
              {capabilities ? <div className="border-t border-outline-variant pt-3">
                <h4 className="text-xs font-medium text-on-surface">Other server capabilities · metadata only</h4>
                <p className="mt-1 text-xs text-on-surface-variant">{capabilities.resources.length} resources and {capabilities.prompts.length} prompts discovered. Synapse has not read resource contents or invoked prompts.</p>
                {capabilities.resources.length ? <ul className="mt-2 space-y-1">{capabilities.resources.map((resource, index) => <li key={`${resource.name}:${index}`} className="break-words text-xs text-on-surface-variant"><span className="font-mono text-on-surface">{resource.name}</span>{resource.description ? ` · ${resource.description}` : ""}</li>)}</ul> : null}
                {capabilities.prompts.length ? <ul className="mt-2 space-y-1">{capabilities.prompts.map((prompt) => <li key={prompt.name} className="break-words text-xs text-on-surface-variant"><span className="font-mono text-on-surface">{prompt.name}</span>{prompt.description ? ` · ${prompt.description}` : ""}</li>)}</ul> : null}
              </div> : null}
              {(executionsByConnection[connection.id] ?? []).length ? <div className="border-t border-outline-variant pt-3"><h4 className="text-xs font-medium text-on-surface">Recent tool executions</h4><ul className="mt-2 space-y-1">{(executionsByConnection[connection.id] ?? []).map((execution) => <li key={execution.id} className="flex min-w-0 flex-wrap justify-between gap-2 text-xs text-on-surface-variant"><span className="break-all font-mono">{execution.tool_name}</span><span>{execution.status}{execution.error_category ? ` · ${execution.error_category}` : ""}</span></li>)}</ul></div> : null}
              <p className="text-xs text-on-surface-variant">AI Workspace offers allowed tools only to providers that support tool calls. Every proposed call needs your approval before it runs.</p>
            </CardContent>
          </Card>;
        })}</div> : <EmptyState icon={<Search className="h-5 w-5" />} title="No MCP connections" description="Connect only a server whose host has been approved by the Synapse operator." />}
      </section>

      <section aria-labelledby="mcp-registry-heading" className="space-y-3">
        <div>
          <h2 id="mcp-registry-heading" className="font-display text-xl text-on-surface">Discover MCP servers</h2>
          <p className="mt-1 text-sm text-on-surface-variant">Searches the official MCP Registry. Published metadata is unverified; discovery does not install or connect a server.</p>
        </div>
        <form onSubmit={(event: FormEvent) => { event.preventDefault(); void searchRegistry(); }} className="flex flex-wrap gap-2">
          <label htmlFor="mcp-registry-search" className="sr-only">Search MCP server names</label>
          <Input id="mcp-registry-search" value={registryQuery} onChange={(event) => setRegistryQuery(event.target.value)} minLength={3} maxLength={120} placeholder="Search server names (at least 3 characters)" className="min-w-0 flex-1" />
          <Button type="submit" variant="secondary" disabled={registryLoading || registryQuery.trim().length < 3}>
            <Search className="h-3.5 w-3.5" />
            <span>{registryLoading ? "Searching…" : "Search registry"}</span>
          </Button>
        </form>
        {registryError ? <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-sm text-error">{registryError}</div> : null}
        {registryItems.length ? (
          <div className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {registryItems.map((item) => (
              <Card key={`${item.name}:${item.version}`}>
                <CardHeader>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {item.categories.map((category) => <Badge key={category} variant="default">{category}</Badge>)}
                    <Badge variant="warning">Published · unverified</Badge>
                  </div>
                  <CardTitle className="break-words">{item.name}</CardTitle>
                  <CardDescription>{item.description}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs text-on-surface-variant">
                  <p>Version {item.version}{item.is_latest ? " · latest" : ""} · Registry status: {item.status}</p>
                  {item.transports.length ? <p>Declared transports: {item.transports.join(", ")}</p> : null}
                  {item.package_types.length ? <p>Package types: {item.package_types.join(", ")}</p> : null}
                  <p className="border-t border-outline-variant pt-2">Not connected. Review and security validation are required before use.</p>
                </CardContent>
              </Card>
            ))}
          </div>
        ) : registryQuery && !registryLoading && !registryError ? (
          <EmptyState icon={<Search className="h-5 w-5" />} title="No registry results" description="Try a broader server name or keyword." />
        ) : null}
        {registryCursor ? <Button variant="secondary" disabled={registryLoading} onClick={() => void searchRegistry(registryCursor)}>Load more MCP servers</Button> : null}
      </section>
    </div>
  );
}
