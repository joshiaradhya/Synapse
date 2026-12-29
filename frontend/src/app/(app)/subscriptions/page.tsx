import type { Metadata } from "next";
import { SubscriptionsWorkspace } from "@/features/subscriptions/subscriptions-workspace";

export const metadata: Metadata = { title: "Subscriptions" };

export default function SubscriptionsPage() {
  return <SubscriptionsWorkspace />;
}
