"use client";

import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface TabOption<T extends string = string> {
  value: T;
  label: string;
  icon?: ReactNode;
  badge?: string | number;
}

export interface TabsProps<T extends string = string> {
  options: readonly TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel: string;
  className?: string;
}

export function Tabs<T extends string = string>({
  options,
  value,
  onChange,
  ariaLabel,
  className,
}: TabsProps<T>) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (options.length === 0) return;

    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % options.length;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + options.length) % options.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = options.length - 1;

    if (nextIndex !== null) {
      event.preventDefault();
      const target = options[nextIndex];
      if (target) {
        onChange(target.value);
        refs.current[nextIndex]?.focus();
      }
    }
  }

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn(
        "inline-flex items-center gap-1 rounded-md border border-outline-variant bg-surface-low p-1",
        className
      )}
    >
      {options.map((option, index) => {
        const isActive = option.value === value;
        return (
          <button
            key={option.value}
            ref={(el) => {
              refs.current[index] = el;
            }}
            role="tab"
            type="button"
            aria-selected={isActive}
            tabIndex={isActive ? 0 : -1}
            onClick={() => onChange(option.value)}
            onKeyDown={(e) => handleKeyDown(e, index)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-sm px-3 py-1.5 text-[13px] font-medium whitespace-nowrap transition-colors duration-100 ease-out",
              isActive
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:text-on-surface hover:bg-surface-container"
            )}
          >
            {option.icon}
            <span>{option.label}</span>
            {option.badge !== undefined ? (
              <span className="rounded-sm bg-surface-container px-1.5 py-0.5 font-mono text-[11px] leading-none text-on-surface-variant tabular-nums">
                {option.badge}
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
