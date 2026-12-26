"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  addEdge,
  Background,
  BackgroundVariant,
  Controls,
  getNodesBounds,
  getViewportForBounds,
  MarkerType,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { toPng, toSvg } from "html-to-image";
import {
  AlertCircle,
  Check,
  Copy,
  Diamond,
  Download,
  Group,
  Loader2,
  Redo2,
  RefreshCw,
  Sparkles,
  Square,
  StickyNote,
  Trash2,
  Type,
  Undo2,
  Circle,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiClientError } from "@/lib/api-client";
import { saveStudioDocument } from "@/services/studio";
import type {
  StudioCanvasDocument,
  StudioCanvasEdge,
  StudioCanvasNode,
  StudioNodeData,
  StudioNodeType,
  StudioWorkspaceDetail,
} from "@/types/api";
import { STUDIO_NODE_TYPES, StudioLabelContext } from "@/features/studio/studio-nodes";

type SaveState = "saved" | "dirty" | "saving" | "conflict" | "error";

interface Snapshot {
  nodes: Node<StudioNodeData, StudioNodeType>[];
  edges: Edge[];
}

const MAX_HISTORY = 50;

function toFlowNodes(raw: StudioCanvasNode[]): Node<StudioNodeData, StudioNodeType>[] {
  return raw.map((n) => ({
    id: n.id,
    type: n.type,
    position: n.position,
    data: n.data,
    width: n.width,
    height: n.height,
    style: n.style,
  }));
}

function toFlowEdges(raw: StudioCanvasEdge[]): Edge[] {
  return raw.map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    type: e.type ?? "smoothstep",
    animated: e.animated ?? false,
    markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
  }));
}

function serializeDocument(
  nodes: Node<StudioNodeData, StudioNodeType>[],
  edges: Edge[],
  viewport: { x: number; y: number; zoom: number }
): StudioCanvasDocument {
  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      type: (n.type ?? "process") as StudioNodeType,
      position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
      data: { ...n.data },
      ...(n.measured?.width ?? n.width ? { width: Math.round(n.measured?.width ?? n.width ?? 160) } : {}),
      ...(n.measured?.height ?? n.height ? { height: Math.round(n.measured?.height ?? n.height ?? 64) } : {}),
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      ...(typeof e.label === "string" && e.label ? { label: e.label } : {}),
      ...(e.type ? { type: e.type } : {}),
      ...(e.animated ? { animated: e.animated } : {}),
    })),
    viewport: {
      x: Math.round(viewport.x),
      y: Math.round(viewport.y),
      zoom: Number(viewport.zoom.toFixed(3)),
    },
  };
}

function downloadDataUrl(dataUrl: string, filename: string) {
  const link = document.createElement("a");
  link.href = dataUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

function StudioCanvasInner({
  workspace,
  onVersionChange,
  onReloadWorkspace,
  onUnauthorized,
}: {
  workspace: StudioWorkspaceDetail;
  onVersionChange: (nextVersion: number) => void;
  onReloadWorkspace: () => void;
  onUnauthorized: () => void;
}) {
  const reactFlow = useReactFlow();
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<StudioNodeData, StudioNodeType>>(
    toFlowNodes(workspace.canvas_data.nodes ?? [])
  );
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(
    toFlowEdges(workspace.canvas_data.edges ?? [])
  );

  const versionRef = useRef<number>(workspace.version);
  const [version, setVersion] = useState<number>(workspace.version);
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const historyRef = useRef<Snapshot[]>([]);
  const futureRef = useRef<Snapshot[]>([]);
  const [historyMeta, setHistoryMeta] = useState({ canUndo: false, canRedo: false });
  const dirtyCounterRef = useRef(0);
  const [dirtyCounter, setDirtyCounter] = useState(0);
  const debounceTimerRef = useRef<number | null>(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
      }
    };
  }, []);

  const pushHistory = useCallback((currentNodes: Node<StudioNodeData, StudioNodeType>[], currentEdges: Edge[]) => {
    const snap: Snapshot = {
      nodes: currentNodes.map((n) => ({ ...n, data: { ...n.data }, position: { ...n.position } })),
      edges: currentEdges.map((e) => ({ ...e })),
    };
    historyRef.current = [...historyRef.current.slice(-(MAX_HISTORY - 1)), snap];
    futureRef.current = [];
    setHistoryMeta({ canUndo: historyRef.current.length > 0, canRedo: false });
  }, []);

  const markDirty = useCallback(() => {
    dirtyCounterRef.current += 1;
    setDirtyCounter(dirtyCounterRef.current);
    setSaveState((prev) => (prev === "conflict" ? "conflict" : "dirty"));
  }, []);

  const handleLabelChange = useCallback(
    (nodeId: string, nextLabel: string) => {
      setNodes((current) => {
        pushHistory(current, edges);
        return current.map((n) =>
          n.id === nodeId ? { ...n, data: { ...n.data, label: nextLabel } } : n
        );
      });
      markDirty();
    },
    [edges, markDirty, pushHistory, setNodes]
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      pushHistory(nodes, edges);
      setEdges((eds) =>
        addEdge(
          {
            ...connection,
            id: `e-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
            type: "smoothstep",
            markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
          },
          eds
        )
      );
      markDirty();
    },
    [edges, markDirty, nodes, pushHistory, setEdges]
  );

  const performSave = useCallback(async () => {
    if (saveState === "conflict") return;
    setSaveState("saving");
    setSaveError(null);
    const vp = reactFlow.getViewport();
    const doc = serializeDocument(nodes, edges, vp);
    try {
      const updated = await saveStudioDocument(workspace.id, versionRef.current, doc);
      if (!isMountedRef.current) return;
      versionRef.current = updated.version;
      setVersion(updated.version);
      onVersionChange(updated.version);
      setSaveState("saved");
    } catch (err) {
      if (!isMountedRef.current) return;
      if (err instanceof ApiClientError) {
        if (err.status === 401) {
          onUnauthorized();
          return;
        }
        if (err.status === 409) {
          setSaveState("conflict");
          setSaveError("This workspace was updated in another session. Reload to get the latest version.");
          return;
        }
        setSaveError(err.message);
      } else {
        setSaveError("Could not save workspace.");
      }
      setSaveState("error");
    }
  }, [edges, nodes, onUnauthorized, onVersionChange, reactFlow, saveState, workspace.id]);

  // Debounced autosave (1.2s after changes)
  useEffect(() => {
    if (dirtyCounter === 0 || saveState === "conflict") return;
    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
    }
    debounceTimerRef.current = window.setTimeout(() => {
      void performSave();
    }, 1200);
    return () => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
      }
    };
  }, [dirtyCounter, performSave, saveState]);

  const handleAddNode = useCallback(
    (type: StudioNodeType) => {
      pushHistory(nodes, edges);
      const vp = reactFlow.getViewport();
      const offset = (nodes.length % 6) * 28;
      const defaultLabels: Record<StudioNodeType, string> = {
        text: "Text block",
        sticky: "New note",
        process: "Process step",
        decision: "Condition?",
        terminal: "Start / End",
        group: "Group",
      };
      const newNode: Node<StudioNodeData, StudioNodeType> = {
        id: `n-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
        type,
        position: {
          x: Math.round((-vp.x + 220 + offset) / vp.zoom),
          y: Math.round((-vp.y + 140 + offset) / vp.zoom),
        },
        data: { label: defaultLabels[type] },
        ...(type === "group" ? { width: 320, height: 220 } : {}),
      };
      setNodes((curr) => [...curr, newNode]);
      markDirty();
    },
    [edges, markDirty, nodes, pushHistory, reactFlow, setNodes]
  );

  const handleDuplicateSelected = useCallback(() => {
    const selected = nodes.filter((n) => n.selected);
    if (selected.length === 0) return;
    pushHistory(nodes, edges);
    const copies = selected.map((n) => ({
      ...n,
      id: `n-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
      position: { x: n.position.x + 36, y: n.position.y + 36 },
      selected: false,
      data: { ...n.data },
    }));
    setNodes((curr) => [...curr, ...copies]);
    markDirty();
  }, [edges, markDirty, nodes, pushHistory, setNodes]);

  const handleDeleteSelected = useCallback(() => {
    const selectedNodeIds = new Set(nodes.filter((n) => n.selected).map((n) => n.id));
    const selectedEdgeIds = new Set(edges.filter((e) => e.selected).map((e) => e.id));
    if (selectedNodeIds.size === 0 && selectedEdgeIds.size === 0) return;
    pushHistory(nodes, edges);
    setNodes((curr) => curr.filter((n) => !selectedNodeIds.has(n.id)));
    setEdges((curr) =>
      curr.filter(
        (e) =>
          !selectedEdgeIds.has(e.id) &&
          !selectedNodeIds.has(e.source) &&
          !selectedNodeIds.has(e.target)
      )
    );
    markDirty();
  }, [edges, markDirty, nodes, pushHistory, setEdges, setNodes]);

  const handleUndo = useCallback(() => {
    const prev = historyRef.current.pop();
    if (!prev) return;
    futureRef.current = [
      ...futureRef.current.slice(-(MAX_HISTORY - 1)),
      {
        nodes: nodes.map((n) => ({ ...n, data: { ...n.data }, position: { ...n.position } })),
        edges: edges.map((e) => ({ ...e })),
      },
    ];
    setNodes(prev.nodes);
    setEdges(prev.edges);
    setHistoryMeta({
      canUndo: historyRef.current.length > 0,
      canRedo: futureRef.current.length > 0,
    });
    markDirty();
  }, [edges, markDirty, nodes, setEdges, setNodes]);

  const handleRedo = useCallback(() => {
    const next = futureRef.current.pop();
    if (!next) return;
    historyRef.current = [
      ...historyRef.current.slice(-(MAX_HISTORY - 1)),
      {
        nodes: nodes.map((n) => ({ ...n, data: { ...n.data }, position: { ...n.position } })),
        edges: edges.map((e) => ({ ...e })),
      },
    ];
    setNodes(next.nodes);
    setEdges(next.edges);
    setHistoryMeta({
      canUndo: historyRef.current.length > 0,
      canRedo: futureRef.current.length > 0,
    });
    markDirty();
  }, [edges, markDirty, nodes, setEdges, setNodes]);

  // Keyboard shortcuts
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable)) {
        return;
      }
      const mod = event.metaKey || event.ctrlKey;
      if (mod && event.key.toLowerCase() === "z") {
        event.preventDefault();
        if (event.shiftKey) handleRedo();
        else handleUndo();
      } else if (mod && event.key.toLowerCase() === "y") {
        event.preventDefault();
        handleRedo();
      } else if (mod && event.key.toLowerCase() === "d") {
        event.preventDefault();
        handleDuplicateSelected();
      } else if (mod && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void performSave();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleDuplicateSelected, handleRedo, handleUndo, performSave]);

  const handleExport = useCallback(
    async (format: "png" | "svg") => {
      const viewportEl = document.querySelector<HTMLElement>(".react-flow__viewport");
      if (!viewportEl) return;
      setExporting(true);
      try {
        const width = 1280;
        const height = 720;
        const isDark = document.documentElement.classList.contains("dark");
        const bgColor = isDark ? "#121317" : "#faf8fe";

        let transform = `translate(0px, 0px) scale(1)`;
        if (nodes.length > 0) {
          const bounds = getNodesBounds(nodes);
          const vp = getViewportForBounds(bounds, width, height, 0.25, 2, 0.15);
          transform = `translate(${vp.x}px, ${vp.y}px) scale(${vp.zoom})`;
        }

        const options = {
          backgroundColor: bgColor,
          width,
          height,
          style: {
            width: `${width}px`,
            height: `${height}px`,
            transform,
          },
        };

        const safeName = workspace.name.toLowerCase().replace(/[^a-z0-9-_]+/g, "-") || "synapse-studio";
        const dataUrl = format === "png" ? await toPng(viewportEl, options) : await toSvg(viewportEl, options);
        downloadDataUrl(dataUrl, `${safeName}.${format}`);
      } finally {
        setExporting(false);
      }
    },
    [nodes, workspace.name]
  );

  const selectedCount = nodes.filter((n) => n.selected).length + edges.filter((e) => e.selected).length;

  return (
    <div className="flex h-full min-h-[540px] flex-col overflow-hidden rounded-md border border-outline-variant bg-surface">
      {/* Main Studio Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-outline-variant bg-surface-low px-3 py-2">
        <div className="flex flex-wrap items-center gap-1">
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("process")} title="Add Process node">
            <Square className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Process</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("decision")} title="Add Decision node">
            <Diamond className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Decision</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("terminal")} title="Add Start/End node">
            <Circle className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Start/End</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("sticky")} title="Add Sticky note">
            <StickyNote className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Note</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("text")} title="Add Text block">
            <Type className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Text</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={() => handleAddNode("group")} title="Add Group container">
            <Group className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Group</span>
          </Button>

          <span className="mx-1 h-4 w-px bg-outline-variant" aria-hidden="true" />

          <Button variant="ghost" size="icon" onClick={handleUndo} disabled={!historyMeta.canUndo} aria-label="Undo" title="Undo (Cmd/Ctrl+Z)">
            <Undo2 className="h-3.5 w-3.5" />
          </Button>
          <Button variant="ghost" size="icon" onClick={handleRedo} disabled={!historyMeta.canRedo} aria-label="Redo" title="Redo (Cmd/Ctrl+Shift+Z)">
            <Redo2 className="h-3.5 w-3.5" />
          </Button>

          {selectedCount > 0 ? (
            <>
              <Button variant="ghost" size="icon" onClick={handleDuplicateSelected} aria-label="Duplicate selected" title="Duplicate (Cmd/Ctrl+D)">
                <Copy className="h-3.5 w-3.5" />
              </Button>
              <Button variant="ghost" size="icon" onClick={handleDeleteSelected} aria-label="Delete selected" title="Delete selected" className="text-error hover:text-error">
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            </>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Save status */}
          {saveState === "saving" ? (
            <Badge variant="secondary">
              <Loader2 className="h-3 w-3 animate-spin" />
              <span>Saving…</span>
            </Badge>
          ) : saveState === "saved" ? (
            <Badge variant="success" dot>
              <Check className="h-3 w-3" />
              <span>Saved v{version}</span>
            </Badge>
          ) : saveState === "dirty" ? (
            <Badge variant="warning" dot>
              Unsaved changes
            </Badge>
          ) : (
            <Badge variant="error" dot>
              {saveState === "conflict" ? "Conflict" : "Save failed"}
            </Badge>
          )}

          {saveState === "error" ? (
            <Button variant="secondary" size="sm" onClick={() => void performSave()}>
              Retry
            </Button>
          ) : null}
          {saveState === "conflict" ? (
            <Button variant="secondary" size="sm" onClick={onReloadWorkspace}>
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Reload</span>
            </Button>
          ) : null}

          <Button variant="secondary" size="sm" onClick={() => void handleExport("png")} disabled={exporting}>
            <Download className="h-3.5 w-3.5" />
            <span>PNG</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={() => void handleExport("svg")} disabled={exporting}>
            <Download className="h-3.5 w-3.5" />
            <span>SVG</span>
          </Button>

          <Button
            variant="ghost"
            size="sm"
            disabled
            title="AI diagram generation is not connected yet (no external provider configured)."
          >
            <Sparkles className="h-3.5 w-3.5 text-on-surface-variant" />
            <span className="hidden md:inline">AI (off)</span>
          </Button>
        </div>
      </div>

      {saveError ? (
        <div role="alert" className="flex items-center gap-2 border-b border-error/40 bg-error-container/25 px-3 py-2 text-[12px] text-error">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{saveError}</span>
        </div>
      ) : null}

      {/* Interactive Canvas */}
      <div className="relative min-h-[480px] flex-1">
        <StudioLabelContext.Provider value={handleLabelChange}>
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={STUDIO_NODE_TYPES}
            onNodesChange={(changes) => {
              onNodesChange(changes);
              const hasRemoval = changes.toArray().some((c) => c.type === "remove");
              if (hasRemoval) markDirty();
            }}
            onEdgesChange={(changes) => {
              onEdgesChange(changes);
              if (changes.toArray().some((c) => c.type === "remove")) markDirty();
            }}
            onNodeDragStart={() => pushHistory(nodes, edges)}
            onNodeDragStop={() => markDirty()}
            onConnect={onConnect}
            onDelete={() => {
              pushHistory(nodes, edges);
              markDirty();
            }}
            defaultViewport={workspace.canvas_data.viewport ?? { x: 0, y: 0, zoom: 1 }}
            fitView={nodes.length > 0}
            deleteKeyCode={["Backspace", "Delete"]}
            multiSelectionKeyCode={["Shift", "Meta", "Control"]}
            proOptions={{ hideAttribution: false }}
          >
            <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="var(--color-outline-variant)" />
            <Controls />
            <MiniMap pannable zoomable />
          </ReactFlow>
        </StudioLabelContext.Provider>
      </div>
    </div>
  );
}

export function StudioCanvasEditor(props: {
  workspace: StudioWorkspaceDetail;
  onVersionChange: (nextVersion: number) => void;
  onReloadWorkspace: () => void;
  onUnauthorized: () => void;
}) {
  return (
    <ReactFlowProvider>
      <StudioCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
