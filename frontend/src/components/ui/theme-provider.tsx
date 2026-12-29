"use client";

import { createContext, useCallback, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";

export type Theme = "dark" | "light";
export type AppearancePreference = Theme | "system";

interface ThemeContextValue {
  theme: Theme;
  setTheme: (theme: AppearancePreference) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);
const STORAGE_KEY = "synapse-theme";
const listeners = new Set<() => void>();

function prefersDarkScheme(): boolean {
  try {
    return typeof window.matchMedia === "function"
      && window.matchMedia("(prefers-color-scheme: dark)").matches;
  } catch {
    return true;
  }
}

function applyThemeToDocument(theme: Theme): void {
  const root = document.documentElement;
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
}

function readTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "light") return "light";
    if (saved === "system") return prefersDarkScheme() ? "dark" : "light";
    return "dark";
  } catch {
    return "dark";
  }
}

function subscribe(callback: () => void): () => void {
  listeners.add(callback);
  const handleStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_KEY) callback();
  };
  window.addEventListener("storage", handleStorage);
  let media: MediaQueryList | null = null;
  try {
    media = typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-color-scheme: dark)")
      : null;
  } catch {
    media = null;
  }
  if (media) {
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", callback);
    } else if (typeof media.addListener === "function") {
      media.addListener(callback);
    }
  }
  return () => {
    listeners.delete(callback);
    window.removeEventListener("storage", handleStorage);
    if (media) {
      if (typeof media.removeEventListener === "function") {
        media.removeEventListener("change", callback);
      } else if (typeof media.removeListener === "function") {
        media.removeListener(callback);
      }
    }
  };
}

function notify() {
  for (const listener of listeners) listener();
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore<Theme>(subscribe, readTheme, () => "dark");

  useEffect(() => {
    applyThemeToDocument(theme);
  }, [theme]);

  const setTheme = useCallback((next: AppearancePreference) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage quota or privacy-mode errors.
    }
    const resolved: Theme =
      next === "dark" || (next === "system" && prefersDarkScheme()) ? "dark" : "light";
    applyThemeToDocument(resolved);
    notify();
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme(readTheme() === "dark" ? "light" : "dark");
  }, [setTheme]);

  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used within a ThemeProvider");
  }
  return ctx;
}
