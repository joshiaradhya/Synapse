import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ModuleFoundation } from "@/components/layout/module-foundation";
import { MODULE_META } from "@/lib/modules";
import { getNavItemByHref } from "@/lib/navigation";

const HREF = "/automations";
export const metadata: Metadata = { title: "Automations" };

export default function AutomationsPage() {
  const item = getNavItemByHref(HREF);
  const meta = MODULE_META[HREF];
  if (!item || !meta) notFound();
  return <ModuleFoundation item={item} {...meta} />;
}
