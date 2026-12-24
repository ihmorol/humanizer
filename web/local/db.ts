import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { PGlite } from "@electric-sql/pglite";

const STUB = fileURLToPath(new URL("./supabase-stub.sql", import.meta.url));
const MIGRATIONS = fileURLToPath(new URL("../supabase/migrations/", import.meta.url));

/** A Postgres with the real migrations: in memory, or kept in `dir`, where a later start runs only the new ones. */
export async function openDb(dir?: string): Promise<PGlite> {
  const db = dir ? new PGlite(dir) : new PGlite();
  await db.exec("create schema if not exists local; create table if not exists local.done (name text primary key)");
  const done = new Set((await db.query<{ name: string }>("select name from local.done")).rows.map((r) => r.name));
  const steps = [
    { name: "supabase-stub.sql", file: STUB },
    ...readdirSync(MIGRATIONS).filter((f) => f.endsWith(".sql")).sort().map((name) => ({ name, file: `${MIGRATIONS}${name}` })),
  ];
  for (const { name, file } of steps.filter((s) => !done.has(s.name))) {
    await db.exec(`begin; ${readFileSync(file, "utf8")}\n; insert into local.done values ('${name}'); commit;`);
  }
  return db;
}
