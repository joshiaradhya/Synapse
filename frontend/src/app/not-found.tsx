import Link from "next/link";
import { Compass } from "lucide-react";
import { EmptyState } from "@/components/ui/empty-state";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-surface px-4">
      <EmptyState
        icon={<Compass className="h-5 w-5" />}
        title="Page not found"
        description="We could not find that page. Check the address or return to your workspace."
        action={
          <Link
            href="/home"
            className="inline-flex h-9 items-center justify-center rounded-sm bg-primary-container px-4 text-[13px] font-medium text-on-primary-container transition-colors hover:brightness-110"
          >
            Return to Home
          </Link>
        }
      />
    </main>
  );
}
