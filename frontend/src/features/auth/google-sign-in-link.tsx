export function GoogleSignInLink() {
  return <a
    href="/api/auth/google/start"
    className="flex min-h-10 w-full items-center justify-center rounded-sm border border-outline-variant bg-surface-lowest px-4 text-[13px] font-medium text-on-surface hover:bg-surface-high focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
  >
    Continue with Google
  </a>;
}
