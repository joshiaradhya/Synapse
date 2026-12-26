import { Suspense } from "react";
import type { Metadata } from "next";
import { LoginForm } from "@/features/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="h-96 rounded-md border border-outline-variant bg-surface-low" />}>
      <LoginForm />
    </Suspense>
  );
}
