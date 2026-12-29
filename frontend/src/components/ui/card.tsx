import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  interactive?: boolean;
  elevated?: boolean;
}

export function Card({ className, interactive = false, elevated = false, ...props }: CardProps) {
  return (
    <div
      className={cn(
        "min-w-0 rounded-md border border-outline-variant transition-colors duration-100 ease-out",
        elevated ? "bg-surface-container" : "bg-surface-low",
        interactive && "hover:bg-surface-high hover:border-outline cursor-pointer",
        className
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div data-density-part="header" className={cn("flex flex-col gap-1 p-5 pb-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      className={cn("text-[15px] leading-[22px] font-semibold tracking-[-0.01em] text-on-surface", className)}
      {...props}
    />
  );
}

export function CardDescription({ className, ...props }: HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("text-[13px] leading-[19px] text-on-surface-variant", className)} {...props} />;
}

export function CardContent({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div data-density-part="content" className={cn("px-5 pb-5", className)} {...props} />;
}

export function CardFooter({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      data-density-part="footer"
      className={cn("flex items-center justify-between gap-3 border-t border-outline-variant px-5 py-3", className)}
      {...props}
    />
  );
}
