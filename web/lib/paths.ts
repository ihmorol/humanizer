const PROTECTED = ["/new", "/orders", "/admin"];

export function needsLogin(pathname: string): boolean {
  return PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Where to go after login or an admin action: only a path on this site. */
export function safeNext(next: string | null): string {
  if (!next?.startsWith("/")) return "/orders";
  // Resolve it the way the browser will; tabs, newlines and backslashes can turn "/..." into "//host".
  const url = new URL(next, "http://same.origin");
  return url.origin === "http://same.origin" ? url.pathname + url.search : "/orders";
}
