"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiClientError } from "@/lib/api-client";
import type { Memory, MemoryCreateInput } from "@/types/api";

interface MemoryFormModalProps {
  open: boolean;
  mode: "create" | "edit";
  initialMemory?: Memory | null;
  onClose: () => void;
  onSubmit: (values: MemoryCreateInput) => Promise<void>;
}

const DEFAULT_CATEGORIES = ["Learning", "Research", "Projects", "Ideas", "Notes", "Personal"];

function MemoryFormContent({
  mode,
  initialMemory,
  onClose,
  onSubmit,
}: Omit<MemoryFormModalProps, "open">) {
  const [title, setTitle] = useState(() => (mode === "edit" && initialMemory ? initialMemory.title : ""));
  const [category, setCategory] = useState(() =>
    mode === "edit" && initialMemory ? initialMemory.category : "Notes"
  );
  const [content, setContent] = useState(() =>
    mode === "edit" && initialMemory ? initialMemory.content : ""
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const errors: Record<string, string> = {};

    const trimmedTitle = title.trim();
    const trimmedCategory = category.trim();
    const trimmedContent = content.trim();

    if (trimmedTitle.length < 3 || trimmedTitle.length > 100) {
      errors.title = "Title must be between 3 and 100 characters.";
    }
    if (trimmedCategory.length < 1 || trimmedCategory.length > 50) {
      errors.category = "Category must be between 1 and 50 characters.";
    }
    if (trimmedContent.length < 5 || trimmedContent.length > 5000) {
      errors.content = "Content must be between 5 and 5000 characters.";
    }

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      await onSubmit({
        title: trimmedTitle,
        category: trimmedCategory,
        content: trimmedContent,
      });
      onClose();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
        if (Object.keys(err.fieldErrors).length > 0) {
          setFieldErrors(err.fieldErrors);
        }
      } else {
        setError("Could not save memory. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="memory-modal-title"
    >
      <button
        type="button"
        aria-label="Close modal"
        onClick={onClose}
        className="fixed inset-0 bg-black/65"
      />
      <div className="relative z-10 w-full max-w-lg rounded-md border border-outline-variant bg-surface-low p-6">
        <div className="mb-5 flex items-start justify-between gap-4">
          <div>
            <h2
              id="memory-modal-title"
              className="font-display text-[26px] font-normal leading-[30px] tracking-[-0.015em] text-on-surface"
            >
              {mode === "edit" ? "Edit memory" : "New memory"}
            </h2>
            <p className="mt-1 text-[13px] text-on-surface-variant">
              Stored privately in PostgreSQL and scoped strictly to your account.
            </p>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {error ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2 text-[13px] text-error"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}

          <Input
            label="Title"
            name="title"
            placeholder="e.g. Distributed consensus notes"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            error={fieldErrors.title}
            hint="3–100 characters"
            maxLength={100}
            required
          />

          <div className="space-y-1.5">
            <Input
              label="Category"
              name="category"
              placeholder="e.g. Learning"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              error={fieldErrors.category}
              hint="1–50 characters"
              maxLength={50}
              required
            />
            <div className="flex flex-wrap gap-1.5 pt-1">
              {DEFAULT_CATEGORIES.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setCategory(preset)}
                  className="rounded-sm border border-outline-variant bg-surface-container px-2 py-0.5 text-[11px] font-medium text-on-surface-variant transition-colors hover:bg-surface-high hover:text-on-surface"
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>

          <label className="flex w-full flex-col gap-1.5">
            <span className="flex items-center justify-between text-[12px] font-medium text-on-surface">
              <span>Content</span>
              <span className="font-mono text-[11px] font-normal text-on-surface-variant tabular-nums">
                {content.length} / 5000
              </span>
            </span>
            <textarea
              name="content"
              rows={6}
              maxLength={5000}
              placeholder="Write down a durable fact, insight, note, or context you want Synapse to remember."
              value={content}
              onChange={(e) => setContent(e.target.value)}
              aria-invalid={Boolean(fieldErrors.content)}
              className="w-full resize-y rounded-sm border border-outline-variant bg-surface-lowest px-3 py-2 text-[13px] leading-[20px] text-on-surface placeholder:text-on-surface-variant/70 transition-colors focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              required
            />
            {fieldErrors.content ? (
              <span role="alert" className="text-[12px] text-error">
                {fieldErrors.content}
              </span>
            ) : null}
          </label>

          <div className="flex items-center justify-end gap-2 border-t border-outline-variant pt-4">
            <Button variant="ghost" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? "Saving…" : mode === "edit" ? "Save changes" : "Create memory"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function MemoryFormModal({
  open,
  mode,
  initialMemory,
  onClose,
  onSubmit,
}: MemoryFormModalProps) {
  if (!open) return null;
  const formKey = mode === "edit" && initialMemory ? `edit-${initialMemory.id}` : "create";
  return (
    <MemoryFormContent
      key={formKey}
      mode={mode}
      initialMemory={initialMemory}
      onClose={onClose}
      onSubmit={onSubmit}
    />
  );
}
