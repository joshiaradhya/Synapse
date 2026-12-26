import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  leftIcon?: ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, hint, error, leftIcon, id, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;
    const hintId = hint ? `${inputId}-hint` : undefined;
    const errorId = error ? `${inputId}-error` : undefined;
    const describedBy = [errorId, hintId].filter(Boolean).join(" ") || undefined;

    return (
      <label htmlFor={inputId} className="flex w-full flex-col gap-1.5">
        {label ? <span className="text-[12px] font-medium text-on-surface">{label}</span> : null}
        <span className="relative flex items-center">
          {leftIcon ? (
            <span
              aria-hidden="true"
              className="pointer-events-none absolute left-3 inline-flex items-center text-on-surface-variant"
            >
              {leftIcon}
            </span>
          ) : null}
          <input
            ref={ref}
            id={inputId}
            aria-invalid={Boolean(error)}
            aria-describedby={describedBy}
            className={cn(
              "h-9 w-full rounded-sm border bg-surface-lowest px-3 text-[13px] text-on-surface placeholder:text-on-surface-variant/70 transition-colors duration-100 ease-out focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary disabled:opacity-50",
              error ? "border-error focus:border-error focus:ring-error" : "border-outline-variant",
              leftIcon && "pl-9",
              className
            )}
            {...props}
          />
        </span>
        {error ? (
          <span id={errorId} role="alert" className="text-[12px] text-error">
            {error}
          </span>
        ) : hint ? (
          <span id={hintId} className="text-[12px] text-on-surface-variant">
            {hint}
          </span>
        ) : null}
      </label>
    );
  }
);

Input.displayName = "Input";
