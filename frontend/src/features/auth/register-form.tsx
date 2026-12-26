"use client";

import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiClientError } from "@/lib/api-client";
import { loginUser, registerUser } from "@/services/auth";
import { getSafeNextPath } from "@/features/auth/redirect";

const noopSubscribe = () => () => {};
const SENSITIVE_PARAMS = ["email", "password", "confirmPassword"];

export function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const nextPath = getSafeNextPath(rawNext);
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Immediately strip any credentials accidentally leaked into URL query params.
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
    if (!normalizedEmail) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8 || password.length > 128) {
      setError("Password must be between 8 and 128 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await registerUser(normalizedEmail, password);
      try {
        await loginUser(normalizedEmail, password);
        router.replace(nextPath);
        router.refresh();
      } catch (loginErr) {
        const reason =
          loginErr instanceof ApiClientError
            ? loginErr.message
            : "Please sign in with your new account.";
        setError(`Account created, but automatic sign-in failed: ${reason}`);
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Unable to create account. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  const loginHref = rawNext ? `/login?next=${encodeURIComponent(nextPath)}` : "/login";

  return (
    <Card elevated>
      <CardHeader className="space-y-2">
        <CardTitle className="font-display text-[clamp(1.75rem,3vw,2rem)] font-normal leading-tight tracking-[-0.02em]">
          Create your account
        </CardTitle>
        <CardDescription>
          Start your private Synapse workspace. Your memories are strictly isolated to your account.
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
            autoComplete="new-password"
            placeholder="At least 8 characters"
            hint="8–128 characters. Stored hashed with Argon2 on the backend."
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />

          <Input
            label="Confirm password"
            type="password"
            name="confirmPassword"
            autoComplete="new-password"
            placeholder="Re-enter your password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />

          <Button type="submit" variant="primary" className="w-full" disabled={submitting || !hydrated}>
            {submitting ? "Creating account…" : "Create account"}
          </Button>
        </form>

        <p className="mt-5 text-center text-[13px] text-on-surface-variant">
          Already have an account?{" "}
          <Link href={loginHref} className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}
