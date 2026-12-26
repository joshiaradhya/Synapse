"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Download, LogOut, Save, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useTheme } from "@/components/ui/theme-provider";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/features/auth/auth-context";
import { exportWorkspaceJson, getSettings, patchSettings } from "@/services/workspace-ext";
import type { AppearanceMode } from "@/types/api";

export function SettingsWorkspace() {
  const { user, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const [displayName, setDisplayName] = useState("");
  const [appearance, setAppearance] = useState<AppearanceMode>(theme);
  const [notifyTasks, setNotifyTasks] = useState(true);
  const [notifyAutomations, setNotifyAutomations] = useState(true);
  const [memoryAutoContext, setMemoryAutoContext] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getSettings()
      .then((s) => {
        if (cancelled) return;
        setDisplayName(s.display_name ?? "");
        setAppearance(s.appearance);
        setNotifyTasks(s.notify_tasks);
        setNotifyAutomations(s.notify_automations);
        setMemoryAutoContext(s.memory_auto_context);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load settings.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await patchSettings({
        display_name: displayName.trim() || null,
        appearance,
        notify_tasks: notifyTasks,
        notify_automations: notifyAutomations,
        memory_auto_context: memoryAutoContext,
      });
      if (appearance === "dark" || appearance === "light") {
        setTheme(appearance);
      }
      setNotice("Preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save preferences.");
    } finally {
      setSaving(false);
    }
  }

  async function handleExport() {
    try {
      const data = await exportWorkspaceJson();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "synapse-export.json";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export workspace data.");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Settings"
        description="Account session, appearance, notifications, privacy preferences, and JSON data export."
        badge={<Badge variant="success" dot>Live API</Badge>}
      />

      {notice ? <div role="status" className="rounded-sm border border-success-tint/30 bg-success-tint/10 px-3 py-2 text-[13px] text-success-tint">{notice}</div> : null}
      {error ? <div role="alert" className="flex items-center gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error"><AlertCircle className="h-4 w-4 shrink-0" /><span>{error}</span></div> : null}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Profile &amp; Preferences</CardTitle>
            <CardDescription>Stored securely per user in PostgreSQL.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
              <Input label="Display name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} maxLength={80} placeholder="Your preferred name" />

              <label className="flex flex-col gap-1.5">
                <span className="text-[12px] font-medium text-on-surface">Appearance</span>
                <select value={appearance} onChange={(e) => setAppearance(e.target.value as AppearanceMode)} className="h-9 rounded-sm border border-outline-variant bg-surface-lowest px-3 text-[13px] text-on-surface">
                  <option value="dark">Dark (default)</option>
                  <option value="light">Light</option>
                  <option value="system">System</option>
                </select>
              </label>

              <div className="space-y-2 pt-1">
                <label className="flex items-center justify-between gap-2 text-[13px]">
                  <span>Task reminders (planned)</span>
                  <input type="checkbox" checked={notifyTasks} onChange={(e) => setNotifyTasks(e.target.checked)} className="h-4 w-4 accent-primary-container" />
                </label>
                <label className="flex items-center justify-between gap-2 text-[13px]">
                  <span>Automation status alerts (planned)</span>
                  <input type="checkbox" checked={notifyAutomations} onChange={(e) => setNotifyAutomations(e.target.checked)} className="h-4 w-4 accent-primary-container" />
                </label>
                <label className="flex items-center justify-between gap-2 text-[13px]">
                  <span>Allow Memory auto-context (future AI)</span>
                  <input type="checkbox" checked={memoryAutoContext} onChange={(e) => setMemoryAutoContext(e.target.checked)} className="h-4 w-4 accent-primary-container" />
                </label>
              </div>

              <Button type="submit" variant="primary" disabled={saving}>
                <Save className="h-3.5 w-3.5" />
                <span>{saving ? "Saving…" : "Save preferences"}</span>
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Account &amp; Security</CardTitle>
              <CardDescription>Protected via HttpOnly session cookie + CSRF double-submit token.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between rounded-sm border border-outline-variant bg-surface-container px-3 py-2.5 text-[13px]">
                <span className="truncate font-medium">{user?.email ?? "Unknown"}</span>
                <Badge variant="success" dot>
                  <ShieldCheck className="h-3 w-3" /> Active
                </Badge>
              </div>
              <Button variant="secondary" onClick={() => void logout()}>
                <LogOut className="h-3.5 w-3.5" />
                <span>Sign out</span>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Data Export</CardTitle>
              <CardDescription>Download your own memories, knowledge, goals, tasks, research, learning paths, and Studio workspaces as JSON. Password hashes are excluded.</CardDescription>
            </CardHeader>
            <CardContent>
              <Button variant="secondary" onClick={() => void handleExport()}>
                <Download className="h-3.5 w-3.5" />
                <span>Export workspace JSON</span>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
