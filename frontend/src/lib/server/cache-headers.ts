/** Prevent browsers and shared caches from storing sensitive auth responses. */
export function withNoStore<T extends Response>(response: T): T {
  response.headers.set("Cache-Control", "no-store");
  return response;
}
