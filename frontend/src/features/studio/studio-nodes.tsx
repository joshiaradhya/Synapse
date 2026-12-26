"use client";

import { createContext, useContext, useState } from "react";
import { Handle, NodeResizer, Position, type Node, type NodeProps } from "@xyflow/react";
import type { StudioNodeData, StudioNodeType } from "@/types/api";
import { cn } from "@/lib/utils";

type StudioNodeProps = NodeProps<Node<StudioNodeData, StudioNodeType>>;

export const StudioLabelContext = createContext<(id: string, nextLabel: string) => void>(() => {});

function NodeLabelEditor({
  label,
  subtitle,
  onCommit,
  align = "center",
  className,
}: {
  label: string;
  subtitle?: string;
  onCommit: (nextLabel: string) => void;
  align?: "left" | "center";
  className?: string;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(label);

  if (editing) {
    return (
      <input
        autoFocus
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={() => {
          setEditing(false);
          const trimmed = draft.trim();
          onCommit(trimmed || label);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            setEditing(false);
            const trimmed = draft.trim();
            onCommit(trimmed || label);
          } else if (e.key === "Escape") {
            setEditing(false);
            setDraft(label);
          }
          e.stopPropagation();
        }}
        className="nodrag w-full rounded-sm border border-primary bg-surface-lowest px-1.5 py-0.5 text-[13px] text-on-surface outline-none"
      />
    );
  }

  return (
    <div
      onDoubleClick={(e) => {
        e.stopPropagation();
        setDraft(label);
        setEditing(true);
      }}
      title="Double-click to edit label"
      className={cn(
        "cursor-text select-none",
        align === "center" ? "text-center" : "text-left",
        className
      )}
    >
      <p className="text-[13px] font-medium leading-tight break-words">{label}</p>
      {subtitle ? (
        <p className="mt-0.5 text-[11px] leading-tight text-on-surface-variant break-words">
          {subtitle}
        </p>
      ) : null}
    </div>
  );
}

function AllHandles() {
  const handleClass = "!h-2.5 !w-2.5 !border-2 !border-surface !bg-primary";
  return (
    <>
      <Handle type="target" position={Position.Top} className={handleClass} />
      <Handle type="target" position={Position.Left} className={handleClass} />
      <Handle type="source" position={Position.Right} className={handleClass} />
      <Handle type="source" position={Position.Bottom} className={handleClass} />
    </>
  );
}

function TextNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "min-w-[120px] px-2 py-1 text-on-surface rounded-sm border",
        selected ? "border-primary bg-surface-container/60" : "border-transparent hover:border-outline-variant"
      )}
    >
      <NodeResizer isVisible={selected} minWidth={80} minHeight={36} lineClassName="!border-primary" handleClassName="!h-2 !w-2 !bg-primary !border-surface" />
      <AllHandles />
      <NodeLabelEditor
        label={String(data.label ?? "Text block")}
        onCommit={(next) => onLabelChange(id, next)}
        align="left"
      />
    </div>
  );
}

function StickyNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "min-h-[88px] min-w-[150px] rounded-md border p-3 text-on-surface",
        "bg-warning-tint/15 border-warning-tint/50",
        selected && "ring-2 ring-primary"
      )}
    >
      <NodeResizer isVisible={selected} minWidth={120} minHeight={72} lineClassName="!border-primary" handleClassName="!h-2 !w-2 !bg-primary !border-surface" />
      <AllHandles />
      <NodeLabelEditor
        label={String(data.label ?? "Sticky note")}
        subtitle={typeof data.subtitle === "string" ? data.subtitle : undefined}
        onCommit={(next) => onLabelChange(id, next)}
        align="left"
      />
    </div>
  );
}

function ProcessNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "flex min-h-[60px] min-w-[150px] items-center justify-center rounded-md border bg-surface-container px-4 py-3 text-on-surface",
        selected ? "border-primary ring-1 ring-primary" : "border-outline-variant"
      )}
    >
      <NodeResizer isVisible={selected} minWidth={120} minHeight={52} lineClassName="!border-primary" handleClassName="!h-2 !w-2 !bg-primary !border-surface" />
      <AllHandles />
      <NodeLabelEditor
        label={String(data.label ?? "Process")}
        subtitle={typeof data.subtitle === "string" ? data.subtitle : undefined}
        onCommit={(next) => onLabelChange(id, next)}
      />
    </div>
  );
}

function DecisionNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "flex min-h-[64px] min-w-[150px] items-center justify-center rounded-md border-2 bg-secondary-container/15 px-4 py-3 text-on-surface",
        selected ? "border-primary ring-1 ring-primary" : "border-secondary/60"
      )}
      style={{
        clipPath: "polygon(12% 0%, 88% 0%, 100% 50%, 88% 100%, 12% 100%, 0% 50%)",
      }}
    >
      <AllHandles />
      <NodeLabelEditor
        label={String(data.label ?? "Decision?")}
        onCommit={(next) => onLabelChange(id, next)}
      />
    </div>
  );
}

function TerminalNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "flex min-h-[46px] min-w-[120px] items-center justify-center rounded-full border bg-primary-container/20 px-5 py-2.5 text-on-surface",
        selected ? "border-primary ring-1 ring-primary" : "border-primary/50"
      )}
    >
      <AllHandles />
      <NodeLabelEditor
        label={String(data.label ?? "Start / End")}
        onCommit={(next) => onLabelChange(id, next)}
      />
    </div>
  );
}

function GroupNode({ id, data, selected }: StudioNodeProps) {
  const onLabelChange = useContext(StudioLabelContext);
  return (
    <div
      className={cn(
        "h-full w-full min-h-[180px] min-w-[260px] rounded-lg border border-dashed bg-surface-low/40 p-3 text-on-surface-variant",
        selected ? "border-primary" : "border-outline-variant"
      )}
    >
      <NodeResizer isVisible={selected} minWidth={200} minHeight={120} lineClassName="!border-primary" handleClassName="!h-2 !w-2 !bg-primary !border-surface" />
      <AllHandles />
      <div className="mb-1 flex items-center gap-2">
        <span className="font-mono text-[10px] uppercase tracking-[0.04em] text-on-surface-variant">
          Group
        </span>
        <NodeLabelEditor
          label={String(data.label ?? "Group")}
          onCommit={(next) => onLabelChange(id, next)}
          align="left"
          className="text-on-surface"
        />
      </div>
    </div>
  );
}

export const STUDIO_NODE_TYPES = {
  text: TextNode,
  sticky: StickyNode,
  process: ProcessNode,
  decision: DecisionNode,
  terminal: TerminalNode,
  group: GroupNode,
};
