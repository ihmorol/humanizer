const PROTECTED = ["/new", "/orders", "/admin"];

export function needsLogin(pathname: string): boolean {
  return PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Where to go after login or an admin action: only a path on this site. */
export function safeNext(next: string | null): string {
  if (!next?.startsWith("/")) return "/orders";
  // Resolve it the way the browser will; tabs, newlines, backslashes and dot segments can turn "/..." into "//host".
  const url = new URL(next, "http://same.origin");
  const path = url.pathname + url.search;
  // A normalised path like "//host" is protocol-relative: refuse it too.
  return url.origin === "http://same.origin" && !path.startsWith("//") ? path : "/orders";
}

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const INPUT_PATH = new RegExp(`^(${UUID})/${UUID}\\.(docx|pdf)$`);

/** Upload paths the server hands out: <user id>/<random uuid>.docx|.pdf */
export function isOwnInputPath(path: string, userId: string): boolean {
  return INPUT_PATH.exec(path)?.[1] === userId;
}
