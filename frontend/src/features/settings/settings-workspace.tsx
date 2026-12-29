"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { AlertCircle, Download, ExternalLink, Search, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { applyUserAppearance } from "@/components/layout/app-shell";
import { useTheme } from "@/components/ui/theme-provider";
import { useAuth } from "@/features/auth/auth-context";
import { exportWorkspaceJson, getSettings, patchSettings } from "@/services/workspace-ext";
import { listAuthSessions, revokeAuthSession, revokeOtherAuthSessions } from "@/services/auth";
import { createDeveloperApiKey, getAiUsageSummary, getDeveloperApiKey, revokeDeveloperApiKey, rotateDeveloperApiKey } from "@/services/ai";
import { describeAiPlan } from "@/features/settings/plan-summary";
import type { AiUsageSummary, AppearanceMode, AuthSession, CreatedDeveloperApiKey, DeveloperApiKeyStatus, UserSettings } from "@/types/api";

type Section = "general" | "appearance" | "notifications" | "privacy" | "intelligence" | "developer";
const SECTIONS: { id: Section; label: string; hint: string }[] = [
  { id: "general", label: "General", hint: "regional, language, landing page" },
  { id: "appearance", label: "Appearance & accessibility", hint: "theme, accent, density, font scale, motion, contrast" },
  { id: "notifications", label: "Notifications", hint: "task, automation, in-app" },
  { id: "privacy", label: "Privacy & security", hint: "sessions, logout, export, account" },
  { id: "intelligence", label: "AI & adaptive intelligence", hint: "memory, learning, model, autonomy, approval" },
  { id: "developer", label: "Developer & data", hint: "API, integrations, MCP, diagnostics, storage" },
];

const DEFAULT_SETTINGS: UserSettings = {
  display_name: null, appearance: "dark", notify_tasks: true, notify_automations: true,
  memory_auto_context: true, privacy_note: null,
  default_landing_page: "home", density: "comfortable", accent_color: "violet",
  font_scale: 100, reduced_motion: false, high_contrast: false, updated_at: null,
};

function Toggle({ label, description, checked, onChange, disabled = false }: { label: string; description: string; checked: boolean; onChange?: (value: boolean) => void; disabled?: boolean }) {
  return <label className="flex min-w-0 items-start justify-between gap-4 rounded-sm border border-outline-variant bg-surface-low px-3 py-3 text-[13px]">
    <span className="min-w-0"><span className="block font-medium text-on-surface">{label}</span><span className="mt-0.5 block text-[12px] leading-5 text-on-surface-variant">{description}</span></span>
    <input aria-label={label} type="checkbox" checked={checked} disabled={disabled || !onChange} onChange={(event) => onChange?.(event.target.checked)} className="mt-1 h-4 w-4 shrink-0 accent-primary-container disabled:opacity-50" />
  </label>;
}

function SettingRow({ label, description, children }: { label: string; description: string; children: ReactNode }) {
  return <div className="flex min-w-0 flex-col gap-2 border-b border-outline-variant/70 py-4 last:border-b-0 sm:flex-row sm:items-center sm:justify-between sm:gap-6"><div className="min-w-0"><p className="text-[13px] font-medium text-on-surface">{label}</p><p className="mt-0.5 max-w-xl text-[12px] leading-5 text-on-surface-variant">{description}</p></div><div className="w-full min-w-0 sm:w-56 sm:shrink-0">{children}</div></div>;
}

function Select({ label, value, options, onChange }: { label: string; value: string | number; options: [string, string][]; onChange: (value: string) => void }) {
  return <label className="flex flex-col gap-1"><span className="sr-only">{label}</span><select aria-label={label} value={value} onChange={(event) => onChange(event.target.value)} className="h-9 w-full rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">{options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></label>;
}

export function SettingsWorkspace() {
  const { user, logout } = useAuth();
  const { setTheme } = useTheme();
  const [settings, setSettings] = useState<UserSettings>(DEFAULT_SETTINGS);
  const baseline = useRef<UserSettings>(DEFAULT_SETTINGS);
  const [section, setSection] = useState<Section>("general");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [sessions, setSessions] = useState<AuthSession[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [sessionPending, setSessionPending] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [developerKey, setDeveloperKey] = useState<DeveloperApiKeyStatus | null>(null);
  const [developerKeyLoading, setDeveloperKeyLoading] = useState(true);
  const [developerKeyPending, setDeveloperKeyPending] = useState(false);
  const [revealedDeveloperKey, setRevealedDeveloperKey] = useState<CreatedDeveloperApiKey | null>(null);
  const [developerKeyError, setDeveloperKeyError] = useState<string | null>(null);
  const [developerKeyNotice, setDeveloperKeyNotice] = useState<string | null>(null);
  const [aiUsage, setAiUsage] = useState<AiUsageSummary | null>(null);

  useEffect(() => {
    let cancelled = false;
    getSettings().then((value) => { if (!cancelled) { setSettings(value); baseline.current = value; } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load preferences."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([getDeveloperApiKey(), getAiUsageSummary()]).then(([key, usage]) => {
      if (!cancelled) { setDeveloperKey(key); setAiUsage(usage); }
    })
      .catch((err) => { if (!cancelled) setDeveloperKeyError(err instanceof Error ? err.message : "Could not load API key status."); })
      .finally(() => { if (!cancelled) setDeveloperKeyLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    listAuthSessions().then((value) => { if (!cancelled) setSessions(value.items); })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Could not load sessions."); })
      .finally(() => { if (!cancelled) setSessionsLoading(false); });
    return () => { cancelled = true; };
  }, []);

  const planSummary = aiUsage ? describeAiPlan(aiUsage) : null;
  const visibleSections = useMemo(() => {
    const query = search.trim().toLowerCase();
    return query ? SECTIONS.filter((item) => `${item.label} ${item.hint}`.toLowerCase().includes(query)) : SECTIONS;
  }, [search]);
  const activeSection = visibleSections.find((item) => item.id === section) ?? visibleSections[0];

  function update<K extends keyof UserSettings>(key: K, value: UserSettings[K]) {
    setSettings((current) => ({ ...current, [key]: value }));
  }

  async function save() {
    if (saving || loading) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const changes: Partial<UserSettings> = {};
      for (const key of Object.keys(DEFAULT_SETTINGS) as (keyof UserSettings)[]) {
        if (key !== "updated_at" && settings[key] !== baseline.current[key]) {
          (changes as Record<string, unknown>)[key] = settings[key];
        }
      }
      if (Object.keys(changes).length === 0) {
        setNotice("There are no unsaved changes.");
        return;
      }
      const saved = await patchSettings(changes);
      setSettings(saved);
      baseline.current = saved;
      setTheme(saved.appearance);
      applyUserAppearance(saved);
      setNotice("Settings saved to your account.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function exportData() {
    if (exporting) return;
    setExporting(true);
    setError(null);
    try {
      const data = await exportWorkspaceJson();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "synapse-export.json";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      setNotice("Your workspace export was downloaded.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export workspace data.");
    } finally {
      setExporting(false);
    }
  }

  async function revoke(id: string) {
    if (sessionPending) return;
    setSessionPending(id);
    setError(null);
    try {
      await revokeAuthSession(id);
      setSessions((current) => current.filter((item) => item.id !== id));
      setNotice("Session signed out.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not revoke that session."); }
    finally { setSessionPending(null); }
  }

  async function revokeOthers() {
    if (sessionPending) return;
    setSessionPending("others");
    setError(null);
    try {
      await revokeOtherAuthSessions();
      setSessions((current) => current.filter((item) => item.current));
      setNotice("Other sessions signed out.");
    } catch (err) { setError(err instanceof Error ? err.message : "Could not sign out other sessions."); }
    finally { setSessionPending(null); }
  }

  async function manageDeveloperKey(action: "create" | "rotate" | "revoke") {
    if (developerKeyPending) return;
    setDeveloperKeyPending(true);
    setDeveloperKeyError(null);
    setDeveloperKeyNotice(null);
    setRevealedDeveloperKey(null);
    try {
      if (action === "revoke") {
        await revokeDeveloperApiKey();
        setDeveloperKey((current) => current ? { ...current, active: false, key_prefix: null, expires_at: null } : current);
        setDeveloperKeyNotice("The API key was revoked. Requests using it will be rejected.");
      } else {
        const created = action === "rotate" ? await rotateDeveloperApiKey() : await createDeveloperApiKey();
        setRevealedDeveloperKey(created);
        setDeveloperKey({ active: true, key_prefix: created.key_prefix, created_at: created.created_at, expires_at: created.expires_at, plan: aiUsage?.plan ?? "personal" });
        setDeveloperKeyNotice(action === "rotate" ? "A new key is active. The previous key was revoked." : "Your key is ready. Copy it now; Synapse will not show it again.");
      }
    } catch (err) {
      setDeveloperKeyError(err instanceof Error ? err.message : "Could not update the API key.");
    } finally {
      setDeveloperKeyPending(false);
    }
  }

  return <div className="flex min-w-0 flex-col gap-6">
    <PageHeader title="Settings" description="Choose how Synapse looks and how supported workspace features behave." actions={<Link href="/profile" className="text-[13px] font-medium text-primary hover:underline">Your profile</Link>} />
    {notice ? <div role="status" className="rounded-sm border border-success-tint/30 bg-success-tint/10 px-3 py-2 text-[13px] text-success-tint">{notice}</div> : null}
    {error ? <div role="alert" className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /><span>{error}</span></div> : null}
    {loading ? <p role="status" className="text-[13px] text-on-surface-variant">Loading settings…</p> : null}
    <div className="grid min-w-0 gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
      <Card className="h-fit"><CardHeader><CardTitle>Categories</CardTitle><CardDescription>Find a setting by category or search.</CardDescription></CardHeader><CardContent className="space-y-3">
        <Input label="Search settings" leftIcon={<Search className="h-3.5 w-3.5" />} value={search} onChange={(event) => { setRevealedDeveloperKey(null); setSearch(event.target.value); }} placeholder="Search settings" />
        <nav aria-label="Settings categories" className="flex gap-1 overflow-x-auto lg:flex-col">
          {visibleSections.map((item) => <button key={item.id} type="button" onClick={() => { if (item.id !== "developer") setRevealedDeveloperKey(null); setSection(item.id); }} aria-current={activeSection?.id === item.id ? "page" : undefined} className={`shrink-0 rounded-sm px-3 py-2 text-left text-[13px] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary ${activeSection?.id === item.id ? "bg-surface-high font-medium text-on-surface" : "text-on-surface-variant hover:bg-surface-container"}`}>{item.label}</button>)}
        </nav>
      </CardContent></Card>
      <div className="min-w-0 space-y-4">
        {!activeSection ? <Card><CardContent className="py-8 text-center text-[13px] text-on-surface-variant">No settings categories match “{search}”.</CardContent></Card> : null}
        {activeSection?.id === "general" ? <Card><CardHeader><CardTitle>General</CardTitle><CardDescription>Regional display preferences and the page opened after signing in.</CardDescription></CardHeader><CardContent>
          <SettingRow label="Default landing page" description="Used after email/password sign-in when you did not request a specific page."><Select label="Default landing page" value={settings.default_landing_page} options={[["home", "Home"], ["tasks-goals", "Tasks & Goals"], ["research", "Research"], ["learning", "Learning"], ["automations", "Automations"]]} onChange={(value) => update("default_landing_page", value as UserSettings["default_landing_page"])} /></SettingRow>
          <p className="pt-2 text-[12px] text-on-surface-variant">Language and time zone are managed with your <Link href="/profile" className="font-medium text-primary hover:underline">profile details</Link>.</p>
        </CardContent></Card> : null}
        {activeSection?.id === "appearance" ? <Card><CardHeader><CardTitle>Appearance &amp; accessibility</CardTitle><CardDescription>These choices apply across the application on this account.</CardDescription></CardHeader><CardContent>
          <SettingRow label="Theme" description="Choose a fixed theme or follow your device setting."><Select label="Theme" value={settings.appearance} options={[["system", "System"], ["dark", "Dark"], ["light", "Light"]]} onChange={(value) => update("appearance", value as AppearanceMode)} /></SettingRow>
          <SettingRow label="Accent colour" description="Changes the primary action and focus colour throughout Synapse."><Select label="Accent colour" value={settings.accent_color} options={[["violet", "Violet"], ["blue", "Blue"], ["teal", "Teal"], ["amber", "Amber"]]} onChange={(value) => update("accent_color", value as UserSettings["accent_color"])} /></SettingRow>
          <SettingRow label="Interface density" description="Compact uses less padding in shared cards; comfortable keeps the current spacing."><Select label="Interface density" value={settings.density} options={[["comfortable", "Comfortable"], ["compact", "Compact"]]} onChange={(value) => update("density", value as UserSettings["density"])} /></SettingRow>
          <SettingRow label="Text scale" description="Adjusts the base text size for controls and content that use the application base scale."><Select label="Text scale" value={settings.font_scale} options={[["90", "Smaller · 90%"], ["100", "Default · 100%"], ["110", "Larger · 110%"], ["125", "Largest · 125%"]]} onChange={(value) => update("font_scale", Number(value) as UserSettings["font_scale"])} /></SettingRow>
          <div className="space-y-2 pt-3"><Toggle label="Reduce motion" description="Minimize animations and transitions across the interface." checked={settings.reduced_motion} onChange={(value) => update("reduced_motion", value)} /><Toggle label="Increase contrast" description="Use stronger outlines around controls and panels." checked={settings.high_contrast} onChange={(value) => update("high_contrast", value)} /></div>
        </CardContent></Card> : null}
        {activeSection?.id === "notifications" ? <Card><CardHeader><CardTitle>Notifications</CardTitle><CardDescription>These preferences control the in-app events currently produced by Synapse.</CardDescription></CardHeader><CardContent className="space-y-2"><Toggle label="Task completion" description="Show an in-app notification when one of your tasks is completed." checked={settings.notify_tasks} onChange={(value) => update("notify_tasks", value)} /><Toggle label="Automation outcomes" description="Show an in-app notification when a supported automation run finishes." checked={settings.notify_automations} onChange={(value) => update("notify_automations", value)} /><p className="pt-2 text-[12px] leading-5 text-on-surface-variant">Email, push, notification sounds, security alerts, and category grouping are unavailable because those delivery and event types are not implemented.</p></CardContent></Card> : null}
        {activeSection?.id === "privacy" ? <>
          <Card id="privacy-security"><CardHeader><CardTitle>Privacy &amp; security</CardTitle><CardDescription>Review your account sessions and control signed-in devices.</CardDescription></CardHeader><CardContent className="space-y-3">
            <div className="flex items-center gap-2 text-[13px]"><ShieldCheck className="h-4 w-4 text-primary" /> Signed in as <span className="break-all font-medium">{user?.email}</span></div>
            {sessionsLoading ? <p role="status" className="text-[13px] text-on-surface-variant">Loading sessions…</p> : null}
            {!sessionsLoading && !sessions.length ? <p className="text-[13px] text-on-surface-variant">No persisted sessions were found. Sign out and back in to manage this session.</p> : null}
            {sessions.map((session) => <div key={session.id} className="flex min-w-0 flex-wrap items-center justify-between gap-3 rounded-sm border border-outline-variant bg-surface-container px-3 py-2.5"><div className="min-w-0 text-[13px]"><p className="font-medium">{session.current ? "Current browser" : "Other session"}</p><p className="text-[12px] text-on-surface-variant">Signed in {new Date(session.created_at).toLocaleString()} · expires {new Date(session.expires_at).toLocaleString()}</p></div>{!session.current ? <Button size="sm" disabled={sessionPending !== null} onClick={() => void revoke(session.id)}>{sessionPending === session.id ? "Signing out…" : "Sign out"}</Button> : <Badge variant="success" dot>Current</Badge>}</div>)}
            {sessions.some((session) => !session.current) ? <Button disabled={sessionPending !== null} onClick={() => void revokeOthers()}>{sessionPending === "others" ? "Signing out…" : "Sign out other sessions"}</Button> : null}
            <Button variant="secondary" onClick={() => void logout()}>Sign out this browser</Button>
          </CardContent></Card>
          <Card><CardHeader><CardTitle>Account data</CardTitle><CardDescription>Export the data currently supported by the workspace export.</CardDescription></CardHeader><CardContent><Button variant="secondary" disabled={exporting} onClick={() => void exportData()}><Download className="h-3.5 w-3.5" />{exporting ? "Preparing export…" : "Download workspace JSON"}</Button><p className="mt-3 text-[12px] text-on-surface-variant">Account deletion and selective retention controls are not available. No deletion request is submitted from this page.</p></CardContent></Card>
        </> : null}
        {activeSection?.id === "intelligence" ? <Card><CardHeader><CardTitle>AI &amp; adaptive intelligence</CardTitle><CardDescription>Manage memory context for AI Workspace and review how server-side AI, retrieval, and MCP approvals behave.</CardDescription></CardHeader><CardContent className="space-y-3 text-[13px] leading-6 text-on-surface-variant"><Toggle label="Include saved memories as AI context" description="When enabled, AI Workspace can attach relevant saved memories as bounded, attributed reference context. Turning this off prevents automatic memory attachment even if requested per message." checked={settings.memory_auto_context} onChange={(value) => update("memory_auto_context", value)} /><p>Chat and embeddings use operator-configured server-side Ollama endpoints. When unconfigured or unavailable, requests return a safe error; ordered failover switches only between configured Ollama instances with no paid-provider fallback. Model selection is server-side only.</p><p>Memory retrieval supports lexical, semantic, and hybrid modes (semantic and hybrid require a configured embedding model and never fall back silently to lexical). Retrieval evaluations in <Link href="/learning" className="text-primary hover:underline">Learning</Link> govern only retrieval ranking weights through explicit approval.</p><p>User-scoped MCP connections in <Link href="/integrations" className="text-primary hover:underline">Integrations</Link> are limited to operator-allowlisted HTTPS hosts. Discovered tools default to denied, allowed calls require explicit per-call approval before execution, and ambiguous running calls can be reconciled without automatic retries. Live external OAuth/provider access depends on server configuration.</p><p>Memory items remain user-managed in the <Link href="/memory" className="text-primary hover:underline">Memory workspace</Link>. Knowledge context in AI chat, user-selectable models, paid fallback providers, autonomous agents, and automatic preference changes are not connected.</p><Badge variant="default">Server-controlled</Badge></CardContent></Card> : null}
        {activeSection?.id === "developer" ? <>
          <Card><CardHeader><CardTitle>Synapse AI API key</CardTitle><CardDescription>Your key identifies your account to the Synapse AI Gateway. It does not connect directly to Ollama or contain provider credentials.</CardDescription></CardHeader><CardContent className="space-y-3 text-[13px] leading-6">
            {developerKeyLoading ? <p role="status" className="text-on-surface-variant">Loading key status…</p> : null}
            {!developerKeyLoading && developerKey?.active ? <p className="text-on-surface-variant">Active key <code className="rounded bg-surface-container px-1.5 py-0.5">{developerKey.key_prefix}…</code> · expires {developerKey.expires_at ? new Date(developerKey.expires_at).toLocaleDateString() : "never"}</p> : null}
            {!developerKeyLoading && !developerKey?.active ? <p className="text-on-surface-variant">No active key. Create one to use the separate developer API. Synapse keeps a hash and shows the complete secret only once.</p> : null}
            {revealedDeveloperKey ? <div role="status" className="space-y-2 rounded-sm border border-outline-variant bg-surface-low p-3"><p className="font-medium text-on-surface">Copy this key now. It will not be shown again.</p><code className="block select-all break-all rounded-sm bg-surface-lowest p-2 text-[12px]">{revealedDeveloperKey.api_key}</code><Button size="sm" variant="secondary" onClick={() => setRevealedDeveloperKey(null)}>Hide key</Button></div> : null}
            {developerKeyError ? <p role="alert" className="text-error">{developerKeyError}</p> : null}
            {developerKeyNotice ? <p role="status" className="text-on-surface-variant">{developerKeyNotice}</p> : null}
            {aiUsage && planSummary ? <div className="grid gap-2 rounded-sm border border-outline-variant bg-surface-low p-3 text-[12px] sm:grid-cols-2"><p>Current plan: <span className="font-medium text-on-surface">{planSummary.planLabel}</span>{planSummary.expiryLabel ? ` · ${planSummary.expiryLabel}` : ""}</p><p>Plan status: {planSummary.statusLabel}</p><p>Requests this minute: {aiUsage.requests_last_minute} / {aiUsage.requests_per_minute_limit}</p><p>Requests today: {aiUsage.requests_today} / {aiUsage.daily_request_limit}</p><p>Requests this month: {aiUsage.requests_this_month} / {aiUsage.monthly_request_limit}</p><p>Concurrent requests: {aiUsage.active_requests} / {aiUsage.concurrent_request_limit}</p><p className="sm:col-span-2">Token counts are estimated from text length; the current local Ollama adapter does not report provider token accounting.</p></div> : null}
            <div className="flex flex-wrap gap-2">{!developerKey?.active ? <Button disabled={developerKeyLoading || developerKeyPending} onClick={() => void manageDeveloperKey("create")}>{developerKeyPending ? "Creating…" : "Create API key"}</Button> : <><Button variant="secondary" disabled={developerKeyPending} onClick={() => void manageDeveloperKey("rotate")}>{developerKeyPending ? "Updating…" : "Rotate key"}</Button><Button variant="secondary" disabled={developerKeyPending} onClick={() => void manageDeveloperKey("revoke")}>Revoke key</Button></>}</div>
            <p className="text-[12px] leading-5 text-on-surface-variant">Personal and Student use the same server-configured model pool and core features. Student access is provisioned and audited by an authorized Synapse operator; self-service upgrades and payment processing are not available. Quotas are enforced by the backend per account, not by this key. Do not put this key in public browser code or share it. <Link href="/subscriptions" className="font-medium text-primary hover:underline">View plans &amp; usage</Link></p>
          </CardContent></Card>
          <Card><CardHeader><CardTitle>Integrations and data</CardTitle><CardDescription>Available account surfaces and current limitations.</CardDescription></CardHeader><CardContent className="space-y-3 text-[13px] leading-6"><Link href="/integrations" className="flex items-center gap-2 text-primary hover:underline">Integration catalog and MCP connections <ExternalLink className="h-3.5 w-3.5" /></Link><p className="text-on-surface-variant">MCP connections are limited to operator-approved hosts; discovered tools default to denied and require confirmation before each call. Diagnostics export and measured storage are not available here. Use the workspace JSON export for supported account data.</p></CardContent></Card>
        </> : null}
        {visibleSections.length > 0 && !visibleSections.some((item) => item.id === section) && search ? <p className="text-[12px] text-on-surface-variant">Search matched categories: {visibleSections.map((item) => item.label).join(", ")}.</p> : null}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-outline-variant pt-4"><p className="text-[12px] text-on-surface-variant">{settings.updated_at ? `Last saved ${new Date(settings.updated_at).toLocaleString()}` : "Changes are saved to your account when you choose Save settings."}</p><div className="flex flex-wrap gap-2"><Button disabled={saving || loading} onClick={() => { setSettings(baseline.current); setNotice("Unsaved changes discarded."); setError(null); }}>Discard changes</Button><Button variant="primary" disabled={saving || loading} onClick={() => void save()}>{saving ? "Saving…" : "Save settings"}</Button></div></div>
      </div>
    </div>
  </div>;
}
