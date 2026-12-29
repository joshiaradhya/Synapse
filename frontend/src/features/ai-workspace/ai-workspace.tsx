"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowUp,
  BookOpen,
  Brain,
  MessageSquarePlus,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/layout/page-header";
import { approveAiToolCall, denyAiToolCall, getAiProviderStatus, listPendingAiToolApprovals, reconcileAiToolCall, sendAiMessage } from "@/services/ai";
import { getSettings, recordLearningFeedback } from "@/services/workspace-ext";
import type { AiContextRef, AiConversation, AiMessage, AiToolApproval } from "@/types/api";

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
  const [memoryPolicyEnabled, setMemoryPolicyEnabled] = useState(true);
  const [retrievalMode, setRetrievalMode] = useState<"auto" | "lexical" | "semantic" | "hybrid">("auto");
  const [providerStatus, setProviderStatus] = useState<{ chat_configured: boolean; embeddings_configured: boolean } | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [feedbackPending, setFeedbackPending] = useState<string | null>(null);
  const [feedbackRecorded, setFeedbackRecorded] = useState<Record<string, string>>({});
  const [pendingApprovals, setPendingApprovals] = useState<AiToolApproval[]>([]);
  const [approvalBusy, setApprovalBusy] = useState<number | null>(null);
  const [approvalClock, setApprovalClock] = useState(0);
  const inFlight = useRef(false);

  useEffect(() => {
    let cancelled = false;
    async function loadControls() {
      try {
        const [status, settings, pending] = await Promise.all([
          getAiProviderStatus(), getSettings(), listPendingAiToolApprovals(),
        ]);
        if (!cancelled) {
          setProviderStatus(status);
          setContextMemoryEnabled(settings.memory_auto_context);
          setMemoryPolicyEnabled(settings.memory_auto_context);
          setPendingApprovals(pending);
        }
      } catch (error) {
        if (!cancelled) setStatusError(error instanceof Error ? error.message : "Could not load AI Workspace settings.");
      }
    }
    void loadControls();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!pendingApprovals.some((approval) => approval.status === "running")) return;
    const timer = window.setInterval(() => setApprovalClock(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, [pendingApprovals]);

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
    if (!activeConversation || sending) return;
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
    if (!activeConversation || inFlight.current || !providerStatus?.chat_configured) return;
    const text = draft.trim();
    if (!text) return;

    inFlight.current = true;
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

    try {
      const refs: AiContextRef[] = [];
      const result = await sendAiMessage({
        conversationId: activeConversation.id,
        messages: nextMessages,
        contextRefs: refs,
        includeMemory: contextMemoryEnabled && memoryPolicyEnabled,
        retrievalMode: retrievalMode === "auto" ? null : retrievalMode,
      });
      const assistantMessage: AiMessage = {
        id: makeId(), role: "assistant", content: result.content, createdAt: new Date().toISOString(),
        contextRefs: result.context_sources.flatMap((source) => {
          const id = Number(source.memory_id);
          return Number.isSafeInteger(id) ? [{ kind: "memory" as const, id, label: `${source.memory_kind} · ${source.provenance}` }] : [];
        }),
      };
      setConversations((prev) => prev.map((c) => c.id === activeConversation.id
        ? { ...c, title: nextTitle, messages: [...nextMessages, assistantMessage], updatedAt: new Date().toISOString() }
        : c));
      setDraft("");
      setPendingApprovals(result.pending_tool_approvals ?? []);
      setNotice(result.tool_warning ?? (result.context_sources.length
        ? `Answered using ${result.context_sources.length} memory source${result.context_sources.length === 1 ? "" : "s"} (${result.retrieval_mode} retrieval).`
        : result.pending_tool_approvals?.length
          ? "The model proposed an external action. Review the exact arguments before approving."
          : `Answered with no memory sources (${result.retrieval_mode} retrieval).`));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "AI request failed. Your draft is still available.");
    } finally {
      inFlight.current = false;
      setSending(false);
    }
  }

  async function approveTool(approvalId: number) {
    if (approvalBusy !== null) return;
    setApprovalBusy(approvalId);
    setNotice(null);
    try {
      const result = await approveAiToolCall(approvalId);
      setPendingApprovals((previous) => [
        ...previous.filter((item) => item.approval_id !== approvalId),
        ...(result.pending_tool_approvals ?? []),
      ]);
      if (result.assistant_content) {
        const assistantMessage: AiMessage = {
          id: makeId(), role: "assistant", content: result.assistant_content,
          createdAt: new Date().toISOString(),
        };
        const targetConversationId = result.conversation_id ?? activeId;
        setConversations((previous) => previous.map((thread) => thread.id === targetConversationId
          ? { ...thread, messages: [...thread.messages, assistantMessage], updatedAt: new Date().toISOString() }
          : thread));
      }
      setNotice(result.continuation_warning ?? (result.pending_tool_approvals?.length
        ? "The model proposed another external action. Review the new arguments before approving."
        : result.assistant_content
          ? result.assistant_content
          : result.is_error
        ? `The provider reported that ${result.status === "failed" ? "the approved tool action failed" : "the tool returned an error"}. Review the returned details before continuing.`
        : `The provider confirmed ${result.status === "completed" ? "the tool action completed" : "the tool action did not complete"}. ${result.content ?? ""}`));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not approve the MCP action. Refresh before trying again.");
      try { setPendingApprovals(await listPendingAiToolApprovals()); } catch { /* Preserve the current state if refresh is unavailable. */ }
    } finally {
      setApprovalBusy(null);
    }
  }

  async function reconcileTool(approvalId: number) {
    if (approvalBusy !== null) return;
    setApprovalBusy(approvalId);
    try {
      const result = await reconcileAiToolCall(approvalId);
      setPendingApprovals((previous) => previous.filter((item) => item.approval_id !== approvalId));
      setNotice(result.detail);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not reconcile the MCP action outcome.");
    } finally {
      setApprovalBusy(null);
    }
  }

  async function denyTool(approvalId: number) {
    if (approvalBusy !== null) return;
    setApprovalBusy(approvalId);
    try {
      await denyAiToolCall(approvalId);
      setPendingApprovals((previous) => previous.filter((item) => item.approval_id !== approvalId));
      setNotice("The proposed MCP action was denied and was not sent to the provider.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not deny the MCP action.");
    } finally {
      setApprovalBusy(null);
    }
  }

  async function rateResponse(messageId: string, outcome: "positive" | "negative") {
    if (feedbackPending || feedbackRecorded[messageId]) return;
    setFeedbackPending(messageId);
    try {
      await recordLearningFeedback({
        kind: "context_usefulness", topic: "AI Workspace response context", outcome, idempotency_key: makeId(),
      });
      setFeedbackRecorded((previous) => ({ ...previous, [messageId]: outcome }));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not record response feedback.");
    } finally {
      setFeedbackPending(null);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="AI Workspace"
        description="Ask the configured server-side model for help. When enabled in Settings, relevant saved memories are supplied as bounded, attributed reference context."
        badge={
          <Badge variant={providerStatus?.chat_configured ? "success" : "warning"} dot>
            {providerStatus?.chat_configured ? "Provider configured" : "Provider unavailable"}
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
          <strong className="font-medium">
            {providerStatus?.chat_configured ? "AI inference is configured on the server." : "No AI inference provider is configured."}
          </strong>{" "}
          {statusError ?? (providerStatus?.chat_configured
            ? "Messages are sent to the configured model. Provider credentials and endpoints stay on the server."
            : "Configure a server-side Ollama URL and chat model to enable inference. Your draft is kept in this browser until you send it.")}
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
                title={providerStatus?.chat_configured ? "Start a conversation" : "AI inference is not configured"}
                description={providerStatus?.chat_configured
                  ? "Your conversation stays in this browser session. Send a message to receive a response from the configured provider."
                  : "Your draft stays in this browser. Configure a server-side provider before sending messages."}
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
                      {msg.role === "assistant" ? "AI response" : "You"}
                    </span>
                  </div>
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                  {msg.role === "assistant" ? (
                    <div className="mt-2 flex items-center gap-1.5" aria-label="Rate whether this answer used context helpfully">
                      <Button type="button" size="sm" variant="ghost" disabled={feedbackPending === msg.id || Boolean(feedbackRecorded[msg.id])} onClick={() => void rateResponse(msg.id, "positive")} aria-label="Helpful answer and context">
                        <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                      <Button type="button" size="sm" variant="ghost" disabled={feedbackPending === msg.id || Boolean(feedbackRecorded[msg.id])} onClick={() => void rateResponse(msg.id, "negative")} aria-label="Unhelpful answer and context">
                        <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                      {feedbackRecorded[msg.id] ? <span className="text-xs text-on-surface-variant">Feedback recorded</span> : null}
                    </div>
                  ) : null}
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
            {pendingApprovals.map((approval) => (
              <section key={approval.approval_id} aria-labelledby={`mcp-approval-${approval.approval_id}`} className="mr-auto max-w-full space-y-3 rounded-md border border-warning-tint/50 bg-warning-tint/10 p-4">
                <div>
                  <h3 id={`mcp-approval-${approval.approval_id}`} className="font-medium text-on-surface">{approval.status === "running" ? "External action outcome pending" : "Review external action"}</h3>
                  <p className="mt-1 text-xs text-on-surface-variant">{approval.connection_name} · <span className="font-mono">{approval.tool_name}</span></p>
                  {approval.status === "pending" && approval.expires_at ? <p className="mt-1 text-xs text-on-surface-variant">The MCP server receives these arguments. Approval expires {new Date(approval.expires_at).toLocaleString()}.</p> : null}
                  {approval.status === "running" ? <p className="mt-1 text-xs text-on-surface-variant">Synapse cannot yet confirm whether the provider completed this action. It will never be automatically repeated. Check the provider before starting a replacement action.</p> : null}
                </div>
                {approval.status === "pending" && approval.arguments ? <pre className="max-h-48 max-w-full overflow-auto whitespace-pre-wrap break-all rounded-sm bg-surface-container p-3 font-mono text-xs text-on-surface">{JSON.stringify(approval.arguments, null, 2)}</pre> : null}
                <div className="flex flex-wrap gap-2">
                  {approval.status === "pending" ? <>
                    <Button type="button" size="sm" disabled={approvalBusy !== null} onClick={() => void approveTool(approval.approval_id)}>{approvalBusy === approval.approval_id ? "Sending…" : "Approve and run once"}</Button>
                    <Button type="button" size="sm" variant="secondary" disabled={approvalBusy !== null} onClick={() => void denyTool(approval.approval_id)}>Deny</Button>
                  </> : <Button type="button" size="sm" variant="secondary" disabled={approvalBusy !== null || !approval.reconcile_after || Date.parse(approval.reconcile_after) > approvalClock} onClick={() => void reconcileTool(approval.approval_id)}>Record outcome as unknown</Button>}
                </div>
              </section>
            ))}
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
                placeholder="Ask the configured AI provider…"
                aria-label="Draft AI message"
                className="min-h-[44px] flex-1 resize-none rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] text-on-surface placeholder:text-on-surface-variant/70 focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              />
              <Button type="submit" variant="primary" size="md" disabled={sending || !providerStatus?.chat_configured || !draft.trim()}>
                <ArrowUp className="h-4 w-4" aria-hidden="true" />
                <span>{sending ? "Sending…" : "Send"}</span>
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
                Memory context follows your saved Settings preference. Knowledge context is not yet connected to this execution path.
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
                  disabled={sending || !memoryPolicyEnabled}
                />
              </label>
              {!memoryPolicyEnabled ? <p className="text-xs text-on-surface-variant">Memory auto-context is disabled in Settings.</p> : null}

              <div className="flex items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-container px-3 py-2 text-[13px] opacity-60">
                <span className="flex items-center gap-2">
                  <BookOpen className="h-4 w-4 text-secondary" aria-hidden="true" />
                  <span>Knowledge Base (unavailable)</span>
                </span>
              </div>

              <label className="block text-[12px] text-on-surface-variant" htmlFor="retrieval-mode">Memory retrieval</label>
              <select id="retrieval-mode" value={retrievalMode} disabled={sending} onChange={(event) => setRetrievalMode(event.target.value as typeof retrievalMode)} className="w-full rounded-sm border border-outline-variant bg-surface-lowest px-2 py-2 text-[13px] text-on-surface">
                <option value="auto">Use adopted strategy</option>
                <option value="lexical">Lexical</option>
                <option value="semantic" disabled={!providerStatus?.embeddings_configured}>Semantic{providerStatus?.embeddings_configured ? "" : " (embedding model not configured)"}</option>
                <option value="hybrid" disabled={!providerStatus?.embeddings_configured}>Hybrid{providerStatus?.embeddings_configured ? "" : " (embedding model not configured)"}</option>
              </select>

              <div className="border-t border-outline-variant pt-3 text-[12px] text-on-surface-variant">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em]">Model Provider</p>
                <p className="mt-1">Chat: {providerStatus?.chat_configured ? "configured" : "not configured"}. Embeddings: {providerStatus?.embeddings_configured ? "configured" : "not configured"}. Provider settings are server-only.</p>
              </div>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
