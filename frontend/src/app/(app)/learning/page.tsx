import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ModuleFoundation } from "@/components/layout/module-foundation";
import { MODULE_META } from "@/lib/modules";
import { getNavItemByHref } from "@/lib/navigation";

const HREF = "/learning";
export const metadata: Metadata = { title: "Learning" };

export default function LearningPage() {
  const item = getNavItemByHref(HREF);
  const meta = MODULE_META[HREF];
  if (!item || !meta) notFound();
  return <ModuleFoundation item={item} {...meta} />;
}
