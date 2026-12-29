"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { listNotifications, markAllNotificationsRead, markNotificationRead } from "@/services/workspace-ext";
import type { NotificationItem } from "@/types/api";

const PAGE_SIZE = 30;

function safeTarget(path: string): string {
  return path.startsWith("/") && !path.startsWith("//") && !path.includes("\\") ? path : "/home";
}

export function NotificationsWorkspace() {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [skip, setSkip] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState<number | "all" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (offset: number) => {
    setLoading(true);
    setError(null);
    try {
      const result = await listNotifications(offset, PAGE_SIZE);
      setItems(result.items);
      setUnreadCount(result.unread_count);
      setSkip(offset);
      setHasMore(result.items.length === PAGE_SIZE);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function initialLoad() {
      try {
        const result = await listNotifications(0, PAGE_SIZE);
        if (cancelled) return;
        setItems(result.items);
        setUnreadCount(result.unread_count);
        setSkip(0);
        setHasMore(result.items.length === PAGE_SIZE);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load notifications.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void initialLoad();
    return () => { cancelled = true; };
  }, []);

  async function handleRead(item: NotificationItem) {
    if (pending !== null || item.read_at) return;
    setPending(item.id);
    setError(null);
    try {
      const updated = await markNotificationRead(item.id);
      setItems((current) => current.map((entry) => entry.id === item.id ? updated : entry));
      setUnreadCount((count) => Math.max(0, count - 1));
      window.dispatchEvent(new Event("synapse:notifications-updated"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark this notification as read.");
    } finally {
      setPending(null);
    }
  }

  async function handleReadAll() {
    if (pending !== null || unreadCount === 0) return;
    setPending("all");
    setError(null);
    try {
      await markAllNotificationsRead();
      const readAt = new Date().toISOString();
      setItems((current) => current.map((item) => item.read_at ? item : { ...item, read_at: readAt }));
      setUnreadCount(0);
      window.dispatchEvent(new Event("synapse:notifications-updated"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark notifications as read.");
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Notifications" description="Review durable updates from completed tasks and automation runs." badge={<span className="rounded-sm border border-outline-variant px-2 py-1 font-mono text-[10px] text-on-surface-variant">{unreadCount} unread</span>} />
      {error ? <div role="alert" className="rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error">{error}</div> : null}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <div><CardTitle>Inbox</CardTitle><CardDescription>Notifications stay in your account until you mark them read.</CardDescription></div>
          <Button size="sm" variant="secondary" disabled={pending !== null || unreadCount === 0} onClick={() => void handleReadAll()}>
            <CheckCheck className="h-3.5 w-3.5" /> {pending === "all" ? "Updating…" : "Mark all read"}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          {loading ? <p role="status" className="py-4 text-center text-[13px] text-on-surface-variant">Loading notifications…</p> : null}
          {!loading && items.length === 0 ? <EmptyState icon={<Bell className="h-5 w-5" />} title="No notifications yet" description="Task completion and automation updates will appear here when they occur." /> : null}
          {!loading ? items.map((item) => (
            <article key={item.id} className={`flex min-w-0 flex-wrap items-start justify-between gap-3 rounded-sm border p-3 ${item.read_at ? "border-outline-variant bg-surface-container" : "border-primary/40 bg-surface-low"}`}>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><h2 className="text-[14px] font-semibold text-on-surface">{item.title}</h2>{!item.read_at ? <span className="rounded-full bg-primary-container px-2 py-0.5 font-mono text-[10px] text-on-primary-container">Unread</span> : null}</div>
                <p className="mt-1 break-words text-[13px] text-on-surface-variant">{item.summary}</p>
                <p className="mt-2 font-mono text-[10px] text-on-surface-variant">{new Date(item.created_at).toLocaleString()}</p>
                <Link className="mt-2 inline-flex text-[12px] font-medium text-primary underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2" href={safeTarget(item.target_path)}>Open related area</Link>
              </div>
              {!item.read_at ? <Button size="sm" variant="secondary" disabled={pending !== null} onClick={() => void handleRead(item)}>{pending === item.id ? "Updating…" : "Mark read"}</Button> : null}
            </article>
          )) : null}
          {!loading && items.length > 0 ? <div className="flex justify-between gap-3 pt-2">
            <Button size="sm" variant="secondary" disabled={loading || skip === 0} onClick={() => void load(Math.max(0, skip - PAGE_SIZE))}>Newer</Button>
            <Button size="sm" variant="secondary" disabled={loading || !hasMore} onClick={() => void load(skip + PAGE_SIZE)}>Older</Button>
          </div> : null}
        </CardContent>
      </Card>
    </div>
  );
}
