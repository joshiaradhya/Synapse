import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "icon";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary:
    "bg-primary-container text-on-primary-container hover:brightness-110 active:brightness-95 border border-transparent",
  secondary:
    "bg-surface-container text-on-surface border border-outline-variant hover:bg-surface-high",
  ghost:
    "bg-transparent text-on-surface-variant border border-transparent hover:bg-surface-high hover:text-on-surface",
  danger:
    "bg-error-container text-on-error-container border border-transparent hover:brightness-105",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-[13px] font-medium gap-1.5",
  md: "h-9 px-4 text-[13px] font-medium gap-2",
  icon: "h-8 w-8 p-0 justify-center",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "secondary", size = "md", type = "button", ...props }, ref) => {
    return (
      <button
        ref={ref}
        type={type}
        className={cn(
          "inline-flex items-center justify-center rounded-sm whitespace-nowrap transition-colors duration-100 ease-out disabled:pointer-events-none disabled:opacity-50",
          variantClasses[variant],
          sizeClasses[size],
          className
        )}
        {...props}
      />
    );
  }
);

Button.displayName = "Button";
