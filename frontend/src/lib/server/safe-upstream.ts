export async function parseJsonSafe(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try { return JSON.parse(text); }
  catch { return { detail: response.ok ? "Backend returned an invalid response" : "Backend request failed" }; }
}
