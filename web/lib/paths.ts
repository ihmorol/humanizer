const PROTECTED = ["/new", "/orders", "/admin"];

export function needsLogin(pathname: string): boolean {
  return PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Where to go after login or an admin action: only a path on this site. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/orders";
}
