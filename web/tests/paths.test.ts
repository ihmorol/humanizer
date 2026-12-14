import { expect, test } from "vitest";
import { isOwnInputPath, needsLogin, safeNext } from "@/lib/paths";

test("ordering, order and admin pages need a login; the rest are public", () => {
  for (const p of ["/new", "/orders", "/orders/abc", "/orders/abc/download", "/admin", "/admin/settings"]) {
    expect(needsLogin(p)).toBe(true);
  }
  for (const p of ["/", "/login", "/auth/callback", "/privacy", "/terms", "/newsletter", "/orderspage"]) {
    expect(needsLogin(p)).toBe(false);
  }
});

test("after login we only go to a path on this site", () => {
  expect(safeNext("/orders/abc")).toBe("/orders/abc");
  expect(safeNext("/new?x=1")).toBe("/new?x=1");
  expect(safeNext(null)).toBe("/orders");
  expect(safeNext("https://evil.example")).toBe("/orders");
  expect(safeNext("//evil.example")).toBe("/orders");
  expect(safeNext("/\\evil.example")).toBe("/orders");
  expect(safeNext("/\t/evil.example")).toBe("/orders");
  expect(safeNext("/\n/evil.example")).toBe("/orders");
  expect(safeNext("/\t\\evil.example")).toBe("/orders");
  expect(safeNext("javascript:alert(1)")).toBe("/orders");
  expect(safeNext("/admin/orders/abc")).toBe("/admin/orders/abc");
  expect(safeNext("/.//evil.example")).toBe("/orders");
  expect(safeNext("/a/..//evil.example")).toBe("/orders");
  expect(safeNext("/%2e//evil.example")).toBe("/orders");
});

test("an order may only use an upload path the server gave this user", () => {
  const me = "a0000000-0000-4000-8000-000000000001";
  const file = "f0000000-0000-4000-8000-00000000000f";
  expect(isOwnInputPath(`${me}/${file}.docx`, me)).toBe(true);
  expect(isOwnInputPath(`${me}/${file}.pdf`, me)).toBe(true);
  expect(isOwnInputPath(`b0000000-0000-4000-8000-000000000002/${file}.docx`, me)).toBe(false);
  expect(isOwnInputPath(`${me}/${file}.txt`, me)).toBe(false);
  expect(isOwnInputPath(`${me}/../x/${file}.docx`, me)).toBe(false);
});
