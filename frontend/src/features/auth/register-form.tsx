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
import { getSettings } from "@/services/workspace-ext";
import { getSafeNextPath } from "@/features/auth/redirect";
import { resolveAuthField } from "@/features/auth/form-values";
import { GoogleSignInLink } from "@/features/auth/google-sign-in-link";

const noopSubscribe = () => () => {};
const SENSITIVE_PARAMS = ["email", "password", "confirmPassword"];

export function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const nextPath = getSafeNextPath(rawNext);
  const googleResult = searchParams.get("google");
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [provisionedApiKey, setProvisionedApiKey] = useState<string | null>(null);
  const [continueTo, setContinueTo] = useState("/home");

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

    const formData = new FormData(event.currentTarget);
    const resolvedEmail = resolveAuthField(email, formData.get("email"));
    const resolvedPassword = resolveAuthField(password, formData.get("password"));
    const resolvedConfirmPassword = resolveAuthField(confirmPassword, formData.get("confirmPassword"));
    if (resolvedEmail !== email) setEmail(resolvedEmail);
    if (resolvedPassword !== password) setPassword(resolvedPassword);
    if (resolvedConfirmPassword !== confirmPassword) setConfirmPassword(resolvedConfirmPassword);

    const normalizedEmail = resolvedEmail.trim().toLowerCase();
    if (!normalizedEmail) {
      setError("Please enter a valid email address.");
      return;
    }
    if (resolvedPassword.length < 8 || resolvedPassword.length > 128) {
      setError("Password must be between 8 and 128 characters.");
      return;
    }
    if (resolvedPassword !== resolvedConfirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const createdAccount = await registerUser(normalizedEmail, resolvedPassword);
      try {
        await loginUser(normalizedEmail, resolvedPassword);
        let destination = nextPath;
        if (!rawNext) {
          try {
            const settings = await getSettings();
            destination = `/${settings.default_landing_page}`;
          } catch {
            destination = "/home";
          }
        }
        if (createdAccount.initial_api_key) {
          setProvisionedApiKey(createdAccount.initial_api_key);
          setContinueTo(destination);
        } else {
          router.replace(destination);
          router.refresh();
        }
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
          Create your personal workspace. Your saved memories and other private data belong to your account.
        </CardDescription>
      </CardHeader>

      <CardContent>
        {googleResult ? <p role="status" className="mb-4 rounded-sm border border-outline-variant px-3 py-2 text-[13px] text-on-surface-variant">
          {googleResult === "unavailable"
            ? "Google sign-in is not configured for this server yet."
            : "Google sign-in could not be completed. Please try again or use email and password."}
        </p> : null}
        <div className="mb-4"><GoogleSignInLink /></div>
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

          <Button type="submit" variant="primary" className="w-full" disabled={submitting || !hydrated} aria-busy={submitting}>
            {submitting ? "Creating account…" : "Create account"}
          </Button>
        </form>

        {provisionedApiKey ? <div className="mt-4 space-y-3 rounded-sm border border-outline-variant bg-surface-low p-3" role="status">
          <p className="text-[13px] font-medium text-on-surface">Your personal Synapse API key — copy it now</p>
          <p className="text-[12px] leading-5 text-on-surface-variant">This key is unique to your account and will not be shown again. It identifies you to the shared Synapse AI Gateway; it is not an Ollama or provider credential.</p>
          <code className="block select-all break-all rounded-sm bg-surface-lowest p-2 text-[12px]">{provisionedApiKey}</code>
          <Button type="button" variant="primary" className="w-full" onClick={() => { setProvisionedApiKey(null); router.replace(continueTo); router.refresh(); }}>Continue to Synapse</Button>
        </div> : null}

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
