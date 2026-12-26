import type { Metadata } from "next";
import { MemoryWorkspace } from "@/features/memory/memory-workspace";

export const metadata: Metadata = { title: "Memory" };

export default function MemoryPage() {
  return <MemoryWorkspace />;
}
