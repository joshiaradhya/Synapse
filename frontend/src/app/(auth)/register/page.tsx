import { Suspense } from "react";
import type { Metadata } from "next";
import { RegisterForm } from "@/features/auth/register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <Suspense fallback={<div className="h-96 rounded-md border border-outline-variant bg-surface-low" />}>
      <RegisterForm />
    </Suspense>
  );
}
