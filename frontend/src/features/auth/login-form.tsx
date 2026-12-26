"use client";

import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiClientError } from "@/lib/api-client";
import { loginUser } from "@/services/auth";
import { getSafeNextPath } from "@/features/auth/redirect";

const noopSubscribe = () => () => {};
const SENSITIVE_PARAMS = ["email", "password"];

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const nextPath = getSafeNextPath(rawNext);
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const url = new URL(window.location.href);
    let mutated = false;
    for (const key of SENSITIVE_PARAMS) {
      if (url.searchParams.has(key)) {
        url.searchParams.delete(key);
        mutated = true;
      }
    }
    if (mutated) {
      window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
    }
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail || !password) {
      setError("Enter both your email address and password.");
      return;
    }

    setSubmitting(true);
    try {
      await loginUser(normalizedEmail, password);
      router.replace(nextPath);
      router.refresh();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to sign in. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  const registerHref = rawNext ? `/register?next=${encodeURIComponent(nextPath)}` : "/register";

  return (
    <Card elevated>
      <CardHeader className="space-y-2">
        <CardTitle className="font-display text-[clamp(1.75rem,3vw,2rem)] font-normal leading-tight tracking-[-0.02em]">
          Sign in to Synapse
        </CardTitle>
        <CardDescription>
          Sessions use HttpOnly cookies via the Next.js server layer—tokens are never stored in browser storage.
        </CardDescription>
      </CardHeader>

      <CardContent>
        <form method="post" onSubmit={handleSubmit} className="space-y-4" noValidate>
          {error ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-sm border border-error/40 bg-error-container/30 px-3 py-2.5 text-[13px] text-error"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}

          <Input
            label="Email"
            type="email"
            name="email"
            autoComplete="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          <Input
            label="Password"
            type="password"
            name="password"
            autoComplete="current-password"
            placeholder="Your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />

          <Button type="submit" variant="primary" className="w-full" disabled={submitting || !hydrated}>
            {submitting ? "Signing in…" : "Sign in"}
          </Button>
        </form>

        <p className="mt-5 text-center text-[13px] text-on-surface-variant">
          New to Synapse?{" "}
          <Link href={registerHref} className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}
