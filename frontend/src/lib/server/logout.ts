/** A successful logout call confirms revocation only when the API says so. */
export function isRevocationConfirmed(status: number, payload: unknown): boolean {
  if (status === 401) return true;
  if (status < 200 || status >= 300 || payload === null || typeof payload !== "object") {
    return false;
  }
  return (payload as { revocation_confirmed?: unknown }).revocation_confirmed === true;
}
