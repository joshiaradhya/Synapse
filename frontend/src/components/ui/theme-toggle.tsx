"use client";

import { Moon, Sun } from "lucide-react";
import { ApiClientError } from "@/lib/api-client";
import { patchSettings } from "@/services/workspace-ext";
import { useTheme } from "@/components/ui/theme-provider";
import { useState } from "react";

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const isDark = theme === "dark";

  async function changeTheme() {
    if (pending) return;
    const next = isDark ? "light" : "dark";
    setPending(true);
    setError(false);

    // Apply immediately so Safari/signed-out views never stall waiting on a
    // network request or SVG mask animation before switching palettes.
    toggleTheme();

    try {
      await patchSettings({ appearance: next });
    } catch (err) {
      // Signed-out auth pages legitimately receive 401; localStorage still persists the choice.
      if (!(err instanceof ApiClientError && err.status === 401)) {
        setError(true);
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <button
        type="button"
        role="switch"
        aria-checked={isDark}
        aria-label={error ? "Theme could not be saved. Try again." : "Dark mode"}
        title={error ? "Theme preference could not be saved to your account" : isDark ? "Switch to light mode" : "Switch to dark mode"}
        onClick={() => void changeTheme()}
        disabled={pending}
        className="theme-switch"
      >
        <span className="theme-switch__track" aria-hidden="true">
          <Sun className="theme-switch__track-icon theme-switch__track-icon--sun" />
          <Moon className="theme-switch__track-icon theme-switch__track-icon--moon" />
          <span className={`theme-switch__thumb${isDark ? " theme-switch__thumb--dark" : ""}`}>
            {isDark ? <Moon /> : <Sun />}
          </span>
        </span>
      </button>
      {error ? <span role="alert" className="sr-only">Theme preference could not be saved. Try again from Settings.</span> : null}
    </>
  );
}
