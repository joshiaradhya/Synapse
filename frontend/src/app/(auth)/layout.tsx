import type { ReactNode } from "react";
import Link from "next/link";
import { redirect } from "next/navigation";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { getServerSessionUser } from "@/lib/server/backend";

export const dynamic = "force-dynamic";

export default async function AuthLayout({ children }: { children: ReactNode }) {
  const user = await getServerSessionUser();
  if (user) {
    redirect("/home");
  }

  return (
    <div className="flex min-h-dvh flex-col bg-surface text-on-surface">
      <header className="flex h-14 items-center justify-between border-b border-outline-variant px-4 md:px-6">
        <Link href="/login" className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className="flex h-7 w-7 items-center justify-center rounded-sm bg-primary-container text-on-primary-container"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4 fill-none stroke-current" strokeWidth={2}>
              <circle cx="6" cy="12" r="2.2" />
              <circle cx="18" cy="6" r="2.2" />
              <circle cx="18" cy="18" r="2.2" />
              <path d="M8.1 11.1 15.9 6.9M8.1 12.9l7.8 4.2" strokeLinecap="round" />
            </svg>
          </span>
          <span className="font-display text-[22px] leading-none tracking-[-0.015em]">Synapse</span>
        </Link>
        <ThemeToggle />
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <div className="w-full max-w-md">{children}</div>
      </main>
    </div>
  );
}
