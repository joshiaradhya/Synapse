import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-md border border-dashed border-outline-variant bg-surface-low/60 px-6 py-12 text-center",
        className
      )}
    >
      {icon ? (
        <div
          aria-hidden="true"
          className="mb-3 flex h-10 w-10 items-center justify-center rounded-md border border-outline-variant bg-surface-container text-on-surface-variant"
        >
          {icon}
        </div>
      ) : null}
      <h3 className="text-[15px] font-semibold text-on-surface">{title}</h3>
      <p className="mt-1 max-w-md text-[13px] leading-[19px] text-on-surface-variant">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
