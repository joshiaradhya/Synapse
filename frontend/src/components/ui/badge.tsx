import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export type BadgeVariant =
  | "default"
  | "numeric"
  | "primary"
  | "secondary"
  | "success"
  | "warning"
  | "error";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  dot?: boolean;
}

const variantClasses: Record<BadgeVariant, string> = {
  default: "bg-surface-container border border-outline-variant text-on-surface-variant",
  numeric: "bg-surface-high border border-transparent text-on-surface-variant font-mono tabular-nums",
  primary: "bg-primary-container/15 border border-primary/30 text-primary",
  secondary: "bg-secondary-container/15 border border-secondary/30 text-secondary",
  success: "bg-success-tint/15 border border-success-tint/30 text-success-tint",
  warning: "bg-warning-tint/15 border border-warning-tint/30 text-warning-tint",
  error: "bg-error-container/40 border border-error/30 text-error",
};

const dotColors: Record<BadgeVariant, string> = {
  default: "bg-outline",
  numeric: "bg-outline",
  primary: "bg-primary",
  secondary: "bg-secondary",
  success: "bg-success-tint",
  warning: "bg-warning-tint",
  error: "bg-error",
};

export function Badge({ className, variant = "default", dot = false, children, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm px-2 py-0.5 text-[12px] leading-[14px] font-medium whitespace-nowrap",
        variantClasses[variant],
        className
      )}
      {...props}
    >
      {dot ? <span aria-hidden="true" className={cn("h-1.5 w-1.5 rounded-full", dotColors[variant])} /> : null}
      {children}
    </span>
  );
}
