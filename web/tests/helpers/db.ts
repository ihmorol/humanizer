import { randomUUID } from "node:crypto";
import type { PGlite } from "@electric-sql/pglite";
import { openDb } from "@/local/db";

/** provider: how the account was made. Google when it isn't given. */
export type Who = { sub: string; email: string; provider?: string | null };
export const A: Who = { sub: "a0000000-0000-4000-8000-000000000001", email: "a@example.com" };
export const B: Who = { sub: "b0000000-0000-4000-8000-000000000002", email: "b@example.com" };
// Upper case on purpose: admin emails match whatever case Google returns.
export const OWNER: Who = { sub: "c0000000-0000-4000-8000-000000000003", email: "Owner@Example.com" };

/** A new database: the Supabase stub, every migration, three users, OWNER as admin. */
export async function freshDb(): Promise<PGlite> {
  const db = await openDb();
  for (const u of [A, B, OWNER]) {
    await db.query("insert into auth.users (id, email) values ($1, $2)", [u.sub, u.email]);
  }
  await db.query("insert into public.admins (email) values ('owner@example.com')");
  return db;
}

/** Run one statement as PostgREST would for this user (null: signed out). Commits unless it throws. */
export async function asUser<T>(db: PGlite, who: Who | null, sql: string, params: unknown[] = []): Promise<T[]> {
  return db.transaction(async (tx) => {
    const provider = who?.provider === undefined ? "google" : who.provider;
    const claims = who
      ? JSON.stringify({ sub: who.sub, email: who.email, role: "authenticated", ...(provider && { app_metadata: { provider, providers: [provider] } }) })
      : "";
    await tx.query("select set_config('request.jwt.claims', $1, true)", [claims]);
    await tx.exec(`set local role ${who ? "authenticated" : "anon"}`);
    return (await tx.query<T>(sql, params)).rows;
  });
}

/** Run one statement as the secret key does (service_role, no claims). */
export async function asService<T>(db: PGlite, sql: string, params: unknown[] = []): Promise<T[]> {
  return db.transaction(async (tx) => {
    await tx.exec("set local role service_role");
    return (await tx.query<T>(sql, params)).rows;
  });
}

/** Insert an order as the server does (secret key, no RLS). Returns its id. */
export async function addOrder(db: PGlite, who: Who, extra: Record<string, unknown> = {}): Promise<string> {
  const row: Record<string, unknown> = {
    user_id: who.sub,
    email: who.email,
    kind: "docx",
    filename: "report.docx",
    words: 1200,
    price_bdt: 1000,
    input_path: `${who.sub}/${randomUUID()}.docx`, // one file, one order (unique index)
    ...extra,
  };
  const cols = Object.keys(row);
  const { rows } = await db.query<{ id: string }>(
    `insert into public.orders (${cols.join(", ")}) values (${cols.map((_, i) => `$${i + 1}`).join(", ")}) returning id`,
    Object.values(row),
  );
  return rows[0].id;
}

export async function orderRow(db: PGlite, id: string): Promise<Record<string, unknown>> {
  return (await db.query<Record<string, unknown>>("select * from public.orders where id = $1", [id])).rows[0];
}
