"use client";

import { useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowUp,
  BookOpen,
  Brain,
  MessageSquarePlus,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/layout/page-header";
import { AI_PROVIDER_STATUS, sendAiMessage } from "@/services/ai";
import type { AiContextRef, AiConversation, AiMessage } from "@/types/api";

function makeId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function createEmptyConversation(): AiConversation {
  return {
    id: makeId(),
    title: "New thread",
    updatedAt: new Date().toISOString(),
    messages: [],
    attachedContext: [],
  };
}

export function AiWorkspaceView() {
  const [conversations, setConversations] = useState<AiConversation[]>(() => [
    createEmptyConversation(),
  ]);
  const [activeId, setActiveId] = useState<string>(() => conversations[0]?.id ?? "");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [contextMemoryEnabled, setContextMemoryEnabled] = useState(true);
  const [contextKnowledgeEnabled, setContextKnowledgeEnabled] = useState(true);

  const activeConversation =
    conversations.find((c) => c.id === activeId) ?? conversations[0] ?? null;

  function handleNewThread() {
    const next = createEmptyConversation();
    setConversations((prev) => [next, ...prev]);
    setActiveId(next.id);
    setDraft("");
    setNotice(null);
  }

  function handleClearThread() {
    if (!activeConversation) return;
    setConversations((prev) =>
      prev.map((c) =>
        c.id === activeConversation.id
          ? { ...c, messages: [], title: "New thread", updatedAt: new Date().toISOString() }
          : c
      )
    );
    setNotice(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activeConversation) return;
    const text = draft.trim();
    if (!text) return;

    setSending(true);
    setNotice(null);

    const userMsg: AiMessage = {
      id: makeId(),
      role: "user",
      content: text,
      createdAt: new Date().toISOString(),
    };

    const nextMessages = [...activeConversation.messages, userMsg];
    const nextTitle =
      activeConversation.messages.length === 0
        ? text.slice(0, 42) + (text.length > 42 ? "…" : "")
        : activeConversation.title;

    setConversations((prev) =>
      prev.map((c) =>
        c.id === activeConversation.id
          ? {
              ...c,
              title: nextTitle,
              messages: nextMessages,
              updatedAt: new Date().toISOString(),
            }
          : c
      )
    );
    setDraft("");

    try {
      const refs: AiContextRef[] = [];
      const result = await sendAiMessage({
        conversationId: activeConversation.id,
        messages: nextMessages,
        contextRefs: refs,
      });
      if (!result.connected) {
        setNotice(result.reason);
      }
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="AI Workspace"
        description="Conversation shell prepared for future memory- and knowledge-grounded model routing."
        badge={
          <Badge variant="warning" dot>
            {AI_PROVIDER_STATUS.label}
          </Badge>
        }
        actions={
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={handleNewThread}>
              <MessageSquarePlus className="h-3.5 w-3.5" />
              <span>New thread</span>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleClearThread}
              disabled={!activeConversation || activeConversation.messages.length === 0}
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Clear</span>
            </Button>
          </div>
        }
      />

      <div
        role="note"
        className="flex items-start gap-2.5 rounded-sm border border-warning-tint/35 bg-warning-tint/10 px-3.5 py-2.5 text-[13px] text-on-surface"
      >
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-warning-tint" aria-hidden="true" />
        <p className="leading-[19px]">
          <strong className="font-medium">No live AI inference backend is connected.</strong>{" "}
          {AI_PROVIDER_STATUS.detail}
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)_280px]">
        {/* Thread history sidebar */}
        <aside aria-label="Conversation history" className="space-y-2">
          <p className="px-1 font-mono text-[11px] font-medium tracking-[0.04em] text-on-surface-variant uppercase">
            Threads (session only)
          </p>
          <div className="space-y-1">
            {conversations.map((thread) => {
              const active = thread.id === activeConversation?.id;
              return (
                <button
                  key={thread.id}
                  type="button"
                  onClick={() => {
                    setActiveId(thread.id);
                    setNotice(null);
                  }}
                  className={
                    active
                      ? "w-full rounded-sm border border-primary/40 bg-surface-high px-3 py-2 text-left text-[13px] font-medium text-on-surface"
                      : "w-full rounded-sm border border-transparent bg-surface-low px-3 py-2 text-left text-[13px] text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
                  }
                >
                  <span className="block truncate">{thread.title}</span>
                  <span className="font-mono text-[10px] text-on-surface-variant tabular-nums">
                    {thread.messages.length} msg
                  </span>
                </button>
              );
            })}
          </div>
        </aside>

        {/* Main message area + composer */}
        <Card className="flex min-h-[480px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {!activeConversation || activeConversation.messages.length === 0 ? (
              <EmptyState
                icon={<Sparkles className="h-5 w-5" />}
                title="Ready for a future AI provider"
                description="Draft prompts below to preview the thread layout. Messages remain strictly in local browser memory until a server-side LLM backend is approved."
                className="border-0 bg-transparent py-16"
              />
            ) : (
              activeConversation.messages.map((msg) => (
                <div
                  key={msg.id}
                  className={
                    msg.role === "user"
                      ? "ml-auto max-w-[85%] rounded-md border border-primary/30 bg-primary-container/15 px-4 py-3 text-[14px] leading-[21px] text-on-surface"
                      : "mr-auto max-w-[85%] rounded-md border border-outline-variant bg-surface-container px-4 py-3 text-[14px] leading-[21px] text-on-surface"
                  }
                >
                  <div className="mb-1 flex items-center justify-between gap-3">
                    <span className="font-mono text-[10px] font-medium tracking-[0.04em] text-on-surface-variant uppercase">
                      {msg.role}
                    </span>
                    <span className="font-mono text-[10px] text-on-surface-variant tabular-nums">
                      Draft only
                    </span>
                  </div>
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                </div>
              ))
            )}

            {notice ? (
              <div
                role="status"
                className="rounded-sm border border-outline-variant bg-surface-container px-3.5 py-2.5 text-[12px] text-on-surface-variant"
              >
                {notice}
              </div>
            ) : null}
          </div>

          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="border-t border-outline-variant p-3"
          >
            <div className="flex items-end gap-2">
              <textarea
                rows={2}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Draft a message to preview the AI Workspace thread (no provider connected)…"
                aria-label="Draft AI message"
                className="min-h-[44px] flex-1 resize-none rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface placeholder:text-on-surface-variant/70 focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              />
              <Button type="submit" variant="primary" size="md" disabled={sending || !draft.trim()}>
                <ArrowUp className="h-4 w-4" aria-hidden="true" />
                <span>Draft</span>
              </Button>
            </div>
          </form>
        </Card>

        {/* Active Context inspector */}
        <aside aria-label="Active Context">
          <Card>
            <CardHeader>
              <CardTitle>Active Context</CardTitle>
              <CardDescription>
                Future retrieval toggles for grounding responses in your Synapse data.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <label className="flex cursor-pointer items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2 text-[13px]">
                <span className="flex items-center gap-2">
                  <Brain className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Personal Memory</span>
                </span>
                <input
                  type="checkbox"
                  checked={contextMemoryEnabled}
                  onChange={(e) => setContextMemoryEnabled(e.target.checked)}
                  className="h-4 w-4 accent-primary-container"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2 text-[13px]">
                <span className="flex items-center gap-2">
                  <BookOpen className="h-4 w-4 text-secondary" aria-hidden="true" />
                  <span>Knowledge Base</span>
                </span>
                <input
                  type="checkbox"
                  checked={contextKnowledgeEnabled}
                  onChange={(e) => setContextKnowledgeEnabled(e.target.checked)}
                  className="h-4 w-4 accent-primary-container"
                />
              </label>

              <div className="border-t border-outline-variant pt-3 text-[12px] text-on-surface-variant">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em]">Model Provider</p>
                <p className="mt-1">Server-side provider abstraction ready (`src/services/ai.ts`). No API keys are stored in the browser.</p>
              </div>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
