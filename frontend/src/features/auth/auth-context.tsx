"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { fetchSession, logoutUser } from "@/services/auth";
import type { User } from "@/types/api";

interface AuthContextValue {
  user: User | null;
  setUser: (user: User | null) => void;
  refreshSession: () => Promise<User | null>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({
  initialUser,
  children,
}: {
  initialUser: User | null;
  children: ReactNode;
}) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(initialUser);

  // Ensure a CSRF double-submit cookie exists for pre-existing authenticated sessions.
  useEffect(() => {
    if (initialUser && !document.cookie.includes("synapse_csrf=")) {
      void fetchSession().catch(() => {
        // Handled lazily on next user interaction.
      });
    }
  }, [initialUser]);

  const refreshSession = useCallback(async () => {
    const session = await fetchSession();
    setUser(session.authenticated ? session.user : null);
    return session.authenticated ? session.user : null;
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } catch {
      // Ensure client still clears user state and navigates to login if CSRF cookie expired.
    } finally {
      setUser(null);
      router.replace("/login");
      router.refresh();
    }
  }, [router]);

  return (
    <AuthContext.Provider value={{ user, setUser, refreshSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
