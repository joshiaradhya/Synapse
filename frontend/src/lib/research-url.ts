export function isSafeResearchUrl(value: string): boolean {
  if (!value.trim()) return true;
  try {
    const url = new URL(value.trim());
    return url.protocol === "https:" && !!url.hostname && url.hostname.includes(".") && !url.username && !url.password;
  } catch { return false; }
}
