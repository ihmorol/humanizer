import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { PGlite } from "@electric-sql/pglite";
import { expect, test } from "vitest";

const read = (path: string) => readFileSync(fileURLToPath(new URL(`../${path}`, import.meta.url)), "utf8");
const files = readdirSync(fileURLToPath(new URL("../supabase/migrations/", import.meta.url))).filter((f) => f.endsWith(".sql")).sort();
const version = (file: string) => file.slice(0, 14);

// python3 -m worker.golive runs the migrations that supabase/applied.sql does not name.
test("applied.sql sees which migrations were run by hand, after each one of them", async () => {
  const db = new PGlite();
  await db.exec(read("local/supabase-stub.sql"));
  await db.exec("create schema supabase_migrations; create table supabase_migrations.schema_migrations (version text primary key, statements text[], name text)");
  const applied = async () => (await db.query<{ version: string }>(read("supabase/applied.sql"))).rows.map((r) => r.version);
  expect(await applied()).toEqual([]);
  for (const [i, file] of files.entries()) {
    await db.exec(read(`supabase/migrations/${file}`));
    // applied.sql names the first files, which nothing recorded. Go-live records each later one when it runs it.
    if (!read("supabase/applied.sql").includes(version(file))) {
      await db.query("insert into supabase_migrations.schema_migrations (version) values ($1)", [version(file)]);
    }
    expect(await applied()).toEqual(files.slice(0, i + 1).map(version));
  }
  // Later ones are known from the record alone.
  await db.exec("insert into supabase_migrations.schema_migrations (version) values ('20270101000000')");
  expect(await applied()).toEqual([...files.map(version), "20270101000000"]);
  await db.close();
});

test("every migration has a version of its own", () => {
  expect(files.every((f) => /^\d{14}_[a-z0-9_]+\.sql$/.test(f))).toBe(true);
  expect(new Set(files.map(version)).size).toBe(files.length);
});
