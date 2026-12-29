/**
 * Prefer React controlled state when populated, otherwise fall back to the raw
 * DOM FormData value so Safari autofill / Keychain values that bypassed
 * synthetic onChange events are still submitted cleanly.
 */
export function resolveAuthField(stateValue: string, formValue: FormDataEntryValue | null): string {
  if (stateValue.length > 0) return stateValue;
  return typeof formValue === "string" ? formValue : "";
}
