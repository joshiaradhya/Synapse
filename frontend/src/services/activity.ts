import { apiRequest } from "@/lib/api-client";
import type { ActivityEvent, ActivityListParams } from "@/types/api";

export async function listActivityEvents(
  params: ActivityListParams = {}
): Promise<ActivityEvent[]> {
  const query = new URLSearchParams();
  if (params.skip !== undefined) query.set("skip", String(params.skip));
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.module) query.set("module", params.module);
  if (params.action) query.set("action", params.action);
  const suffix = query.toString();
  return apiRequest<ActivityEvent[]>(suffix ? `/api/activity?${suffix}` : "/api/activity", {
    method: "GET",
  });
}
