import { existsSync, readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { NextRequest } from "next/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import { publicKeys } from "@/lib/supabase/keys";
import { proxy } from "@/proxy";

const file = (path: string) => fileURLToPath(new URL(`../${path}`, import.meta.url));
const setKeys = (url: string, key: string) => {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", url);
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", key);
};
afterEach(() => vi.unstubAllEnvs());

describe("before the keys are set", () => {
  test("both keys or none", () => {
    setKeys("", "");
    expect(publicKeys()).toBeNull();
    setKeys("https://ref.supabase.co", " ");
    expect(publicKeys()).toBeNull();
    setKeys(" https://ref.supabase.co/ ", " sb_publishable_x\n"); // pasted with a space, a slash and a line end
    expect(publicKeys()).toEqual({ url: "https://ref.supabase.co", key: "sb_publishable_x" });
  });

  test("an address that is no address counts as missing, so the site still opens", () => {
    setKeys("your project url here", "sb_publishable_x");
    expect(publicKeys()).toBeNull();
  });

  test("the public pages open, and the signed-in ones lead to the login page", async () => {
    setKeys("", "");
    const open = await proxy(new NextRequest("https://site.test/pricing"));
    expect(open.status).toBe(200);
    expect(open.headers.get("location")).toBeNull();
    const closed = await proxy(new NextRequest("https://site.test/orders/1?error=x"));
    expect(closed.headers.get("location")).toBe("https://site.test/login?next=%2Forders%2F1%3Ferror%3Dx");
  });

  test("no page reads the keys by itself, so none can fail without them", () => {
    const code = ["app", "lib"].flatMap((dir) =>
      readdirSync(file(dir), { recursive: true, encoding: "utf8" }).filter((f) => /\.tsx?$/.test(f)).map((f) => `${dir}/${f}`));
    const readers = [...code, "proxy.ts"].filter((f) => /process\.env\.(NEXT_PUBLIC_SUPABASE|SUPABASE)/.test(readFileSync(file(f), "utf8")));
    expect(readers.sort()).toEqual(["lib/supabase/admin.ts", "lib/supabase/keys.ts"]);
  });
});

test("the build needs no other site: the fonts are in the repo, with their licence", () => {
  const layout = readFileSync(file("app/layout.tsx"), "utf8");
  expect(layout).not.toMatch(/font\/google/);
  const used = [...layout.matchAll(/\.\/fonts\/([\w-]+)\.woff2/g)].map((m) => m[1]);
  expect(used).toHaveLength(4);
  for (const name of used) expect(existsSync(file(`app/fonts/${name}.woff2`)), name).toBe(true);
  const licence = readFileSync(file("app/fonts/OFL.txt"), "utf8");
  for (const owner of ["The Inter Project Authors", "The Anek Project Authors", "IBM Corp"]) expect(licence).toContain(owner);
});
