/** A small stand-in for Supabase, so the web app and the worker run on one PC without an account.
 *
 * It answers only the calls that this project makes: tables and functions (PostgREST), Google
 * sign-in (a page with test users), and private files. The database is PGlite with the real
 * migrations, so row-level security, grants and functions behave as they do online. A request it
 * doesn't know gets an error, never a guess. It listens on this computer only.
 */
import { createHash, createHmac, randomUUID, timingSafeEqual } from "node:crypto";
import { createServer, type IncomingMessage } from "node:http";
import type { AddressInfo } from "node:net";
import type { PGlite, Transaction } from "@electric-sql/pglite";
import { openDb } from "./db.ts";

export const USERS = {
  customer: { id: "a0000000-0000-4000-8000-00000000000a", email: "customer@example.com", label: "a customer" },
  second: { id: "b0000000-0000-4000-8000-00000000000b", email: "second@example.com", label: "another customer" },
  operator: { id: "c0000000-0000-4000-8000-00000000000c", email: "operator@example.com", label: "the operator" },
} as const;
type UserName = keyof typeof USERS;

export type Local = { url: string; db: PGlite; close: () => Promise<void> };
type Options = { port: number; dir?: string; publishable: string; secret: string };

const HOUR = 3600;
const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*, authorization",
  "access-control-allow-methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
};

class Refused extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

// ---------- Signed tokens: sessions, and links to one file ----------

type Claims = Record<string, unknown> & { exp: number };
const now = () => Math.floor(Date.now() / 1000);
const part = (v: unknown) => Buffer.from(JSON.stringify(v)).toString("base64url");

function sign(claims: Record<string, unknown>, seconds: number, key: string): string {
  const body = `${part({ alg: "HS256", typ: "JWT" })}.${part({ ...claims, iat: now(), exp: now() + seconds })}`;
  return `${body}.${createHmac("sha256", key).update(body).digest("base64url")}`;
}

function verify(token: string, use: string, key: string): Claims | null {
  const [head, body, mac] = token.split(".");
  if (!mac) return null;
  const want = createHmac("sha256", key).update(`${head}.${body}`).digest();
  const got = Buffer.from(mac, "base64url");
  if (got.length !== want.length || !timingSafeEqual(got, want)) return null;
  const claims = JSON.parse(Buffer.from(body, "base64url").toString()) as Claims;
  return claims.use === use && claims.exp > now() ? claims : null;
}

// ---------- SQL text. Values are quoted literals of unknown type, as PostgREST sends them ----------

const lit = (v: string) => `'${v.replaceAll("'", "''")}'`;

function ident(name: string): string {
  if (!/^[a-z_][a-z0-9_]*$/.test(name)) throw new Refused(400, "PGRST100", `not a name this stand-in accepts: ${name}`);
  return `"${name}"`;
}

const OPS: Record<string, string> = { eq: "=", neq: "<>", gt: ">", gte: ">=", lt: "<", lte: "<=" };

function condition(column: string, value: string): string {
  const col = ident(column);
  const dot = value.indexOf(".");
  const op = value.slice(0, dot);
  const arg = value.slice(dot + 1);
  if (op in OPS) return `${col} ${OPS[op]} ${lit(arg)}`;
  if (op === "is" && /^(null|true|false)$/.test(arg)) return `${col} is ${arg}`;
  if (value === "not.is.null") return `${col} is not null`;
  if (op === "in" && /^\(.+\)$/.test(arg)) {
    const items = arg.slice(1, -1).match(/"(?:[^"\\]|\\.)*"|[^,]+/g) ?? [];
    return `${col} in (${items.map((i) => lit(i.startsWith('"') ? i.slice(1, -1).replace(/\\(.)/g, "$1") : i)).join(", ")})`;
  }
  throw new Refused(400, "PGRST100", `this stand-in has no filter "${value.slice(0, 40)}"`);
}

const NOT_FILTERS = new Set(["select", "order", "limit", "offset", "columns"]);

function where(q: URLSearchParams, skip: string[] = []): string {
  const all = [...q].filter(([k]) => !NOT_FILTERS.has(k) && !skip.includes(k)).map(([k, v]) => condition(k, v));
  return all.length ? ` where ${all.join(" and ")}` : "";
}

const columns = (q: URLSearchParams) =>
  (q.get("select") ?? "*").split(",").map((c) => (c.trim() === "*" ? "*" : ident(c.trim()))).join(", ");

function tail(q: URLSearchParams): string {
  const order = q.get("order")?.split(",").map((o) => {
    const [col, dir = "asc"] = o.split(".");
    return `${ident(col)} ${dir === "desc" ? "desc" : "asc"}`;
  });
  const count = (k: string) => (q.has(k) ? ` ${k} ${Number.parseInt(q.get(k)!, 10) || 0}` : "");
  return `${order ? ` order by ${order.join(", ")}` : ""}${count("limit")}${count("offset")}`;
}

// ---------- The server ----------

export async function startLocal({ port, dir, publishable, secret }: Options): Promise<Local> {
  const db = await openDb(dir);
  await db.exec(`
    set timezone = 'UTC';
    create table if not exists local.files (
      bucket text, name text, id uuid default gen_random_uuid(), created_at timestamptz default now(),
      mime text, bytes bytea, primary key (bucket, name));
    insert into public.admins (email) values (${lit(USERS.operator.email)}) on conflict do nothing;`);
  for (const u of Object.values(USERS)) {
    await db.query("insert into auth.users (id, email) values ($1, $2) on conflict do nothing", [u.id, u.email]);
  }
  const codes = new Map<string, { user: UserName; challenge: string }>();

  // ----- who is calling -----

  function caller(req: Request): { role: "anon" | "authenticated" | "service_role"; claims: Claims | null } {
    const key = req.headers.get("apikey") ?? "";
    const bearer = (req.headers.get("authorization") ?? "").replace(/^Bearer /i, "");
    if (key !== publishable && key !== secret) throw new Refused(401, "PGRST301", "No API key found in request");
    if (bearer.includes(".")) {
      const claims = verify(bearer, "access", secret);
      if (!claims) throw new Refused(401, "PGRST303", "JWT expired or changed");
      return { role: "authenticated", claims };
    }
    return { role: key === secret ? "service_role" : "anon", claims: null };
  }

  /** Run `work` as PostgREST would for this caller: its role, its claims, one transaction. */
  function as<T>(req: Request, work: (tx: Transaction) => Promise<T>): Promise<T> {
    const { role, claims } = caller(req);
    return db.transaction(async (tx) => {
      await tx.exec(`select set_config('request.jwt.claims', ${lit(claims ? JSON.stringify(claims) : "")}, true); set local role ${role}`);
      return work(tx);
    });
  }

  // ----- tables and functions -----

  const read = async (tx: Transaction, sql: string) =>
    JSON.parse((await tx.query<{ body: string }>(`select coalesce(json_agg(t), '[]')::text as body from (${sql}) t`)).rows[0].body) as unknown[];

  function shape(req: Request, rows: unknown[], status = 200): Response {
    if (!req.headers.get("accept")?.includes("vnd.pgrst.object")) return json(rows, status);
    if (rows.length !== 1) {
      throw Object.assign(new Refused(406, "PGRST116", "Cannot coerce the result to a single JSON object"), { details: `The result contains ${rows.length} rows` });
    }
    return json(rows[0], status);
  }

  async function table(req: Request, name: string, q: URLSearchParams): Promise<Response> {
    const t = `public.${ident(name)}`;
    if (req.method === "GET") return as(req, async (tx) => shape(req, await read(tx, `select ${columns(q)} from ${t}${where(q)}${tail(q)}`)));
    const body = await req.text();
    const cols = Object.keys(JSON.parse(body)).map(ident).join(", ");
    const values = `select ${cols} from json_populate_record(null::${t}, ${lit(body)}::json)`;
    const inserting = req.method === "POST";
    if (!inserting && req.method !== "PATCH") throw new Refused(405, "PGRST117", `this stand-in has no ${req.method}`);
    const sql = inserting ? `insert into ${t} (${cols}) ${values}` : `update ${t} set (${cols}) = (${values})${where(q)}`;
    return as(req, async (tx) => {
      if (!req.headers.get("prefer")?.includes("return=representation")) {
        await tx.exec(sql);
        return new Response(null, { status: inserting ? 201 : 204 });
      }
      const { rows } = await tx.query<{ body: string }>(
        `with t as (${sql} returning ${columns(q)}) select coalesce(json_agg(t), '[]')::text as body from t`);
      return shape(req, JSON.parse(rows[0].body), inserting ? 201 : 200);
    });
  }

  async function rpc(req: Request, name: string, q: URLSearchParams): Promise<Response> {
    const text = req.method === "POST" ? await req.text() : "";
    const args = (text ? JSON.parse(text) : {}) as Record<string, unknown>;
    return as(req, async (tx) => {
      const found = await tx.query<{ names: string[] | null; types: string[]; set: boolean; void: boolean }>(
        `select proargnames as names, proretset as set, prorettype = 'void'::regtype as void,
                array(select format_type(t, null) from unnest(proargtypes) with ordinality u(t, n) order by n) as types
           from pg_proc where proname = ${lit(name)} and pronamespace = 'public'::regnamespace`);
      const fn = found.rows[0];
      const given = Object.keys(args);
      if (!fn || given.length !== fn.types.length || given.some((a) => !fn.names?.includes(a))) {
        throw new Refused(404, "PGRST202", `Could not find the function public.${name}(${given.join(", ")})`);
      }
      const value = (v: unknown) => (v === null || v === undefined ? "null" : lit(typeof v === "object" ? JSON.stringify(v) : String(v)));
      const call = `public.${ident(name)}(${given.map((a) => `${ident(a)} => ${value(args[a])}::${fn.types[fn.names!.indexOf(a)]}`).join(", ")})`;
      if (fn.set) return shape(req, await read(tx, `select ${columns(q)} from ${call}${where(q)}${tail(q)}`));
      const { rows } = await tx.query<{ v: string | null }>(`select to_json(${call})::text as v`);
      return fn.void ? new Response(null, { status: 204 }) : json(rows[0].v === null ? null : JSON.parse(rows[0].v));
    });
  }

  // ----- sign-in -----

  /** How the account was made. Supabase puts it in the user and in the session token, and is_admin() reads it. */
  const app_metadata = { provider: "google", providers: ["google"] };
  const user = (name: UserName) => ({
    id: USERS[name].id, email: USERS[name].email, aud: "authenticated", role: "authenticated",
    app_metadata, user_metadata: { full_name: USERS[name].label },
    created_at: "2026-01-01T00:00:00Z",
  });
  const nameOf = (id: unknown) => (Object.keys(USERS) as UserName[]).find((n) => USERS[n].id === id);

  function session(name: UserName): Response {
    const { id, email } = USERS[name];
    return json({
      access_token: sign({ use: "access", sub: id, email, role: "authenticated", aud: "authenticated", app_metadata }, HOUR, secret),
      refresh_token: sign({ use: "refresh", sub: id }, 30 * 24 * HOUR, secret),
      token_type: "bearer", expires_in: HOUR, expires_at: now() + HOUR, user: user(name),
    });
  }

  function home(to: string | null): URL {
    const url = URL.canParse(to ?? "") ? new URL(to!) : null;
    if (!url || !["localhost", "127.0.0.1"].includes(url.hostname)) throw new Refused(400, "validation_failed", "redirect_to must be on this computer");
    return url;
  }

  async function auth(req: Request, path: string, q: URLSearchParams): Promise<Response> {
    if (path === "authorize") {
      home(q.get("redirect_to"));
      const links = (Object.keys(USERS) as UserName[]).map((n) => {
        const pick = new URLSearchParams({ user: n, redirect_to: q.get("redirect_to")!, code_challenge: q.get("code_challenge") ?? "" });
        return `<a href="/auth/v1/pick?${pick.toString().replaceAll("&", "&amp;")}">Continue as ${USERS[n].label}<small>${USERS[n].email}</small></a>`;
      });
      return new Response(SIGN_IN.replace("<!--links-->", links.join("")), { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    if (path === "pick") {
      const back = home(q.get("redirect_to"));
      const name = q.get("user") as UserName;
      if (!Object.hasOwn(USERS, name)) throw new Refused(400, "validation_failed", "no such test user");
      const code = randomUUID();
      codes.set(code, { user: name, challenge: q.get("code_challenge") ?? "" });
      back.searchParams.set("code", code);
      return new Response(null, { status: 302, headers: { location: back.toString() } });
    }
    if (path === "token" && q.get("grant_type") === "pkce") {
      const { auth_code, code_verifier } = (await req.json()) as { auth_code: string; code_verifier: string };
      const saved = codes.get(auth_code);
      codes.delete(auth_code);
      if (!saved || createHash("sha256").update(String(code_verifier)).digest("base64url") !== saved.challenge) {
        throw new Refused(400, "bad_code_verifier", "invalid flow state");
      }
      return session(saved.user);
    }
    if (path === "token" && q.get("grant_type") === "refresh_token") {
      const name = nameOf(verify(((await req.json()) as { refresh_token: string }).refresh_token ?? "", "refresh", secret)?.sub);
      if (!name) throw new Refused(400, "refresh_token_not_found", "Invalid Refresh Token");
      return session(name);
    }
    const { claims } = caller(req);
    const name = nameOf(claims?.sub);
    if (!name) throw new Refused(401, "no_authorization", "This endpoint requires a valid Bearer token");
    if (path === "user") return json(user(name));
    if (path === "logout") return new Response(null, { status: 204 });
    throw new Refused(404, "not_found", `this stand-in has no auth/v1/${path}`);
  }

  // ----- files -----

  const fileError = (status: number, error: string, message: string) => json({ statusCode: String(status), error, message }, 400);

  /** The file in a request: raw, or the form that storage-js sends for a Blob. */
  async function fileOf(req: Request): Promise<{ bytes: Uint8Array; mime: string }> {
    const type = req.headers.get("content-type") ?? "application/octet-stream";
    if (!type.startsWith("multipart/form-data")) return { bytes: new Uint8Array(await req.arrayBuffer()), mime: type.split(";")[0] };
    const file = [...(await req.formData()).values()].find((v) => typeof v !== "string") as File;
    return { bytes: new Uint8Array(await file.arrayBuffer()), mime: (file.type || "application/octet-stream").split(";")[0] };
  }

  async function store(req: Request, bucket: string, name: string, upsert: boolean): Promise<Response> {
    const { bytes, mime } = await fileOf(req);
    const { rows } = await db.query<{ size: number | null; types: string[] | null }>(
      "select file_size_limit as size, allowed_mime_types as types from storage.buckets where id = $1", [bucket]);
    if (!rows.length) return fileError(404, "Bucket not found", "Bucket not found");
    if (rows[0].size && bytes.length > Number(rows[0].size)) return fileError(413, "Payload too large", "The object exceeded the maximum allowed size");
    if (rows[0].types && !rows[0].types.includes(mime)) return fileError(415, "invalid_mime_type", `mime type ${mime} is not supported`);
    const replace = upsert ? "do update set bytes = excluded.bytes, mime = excluded.mime" : "do nothing";
    const saved = await db.query<{ id: string }>(
      `insert into local.files (bucket, name, mime, bytes) values ($1, $2, $3, $4) on conflict (bucket, name) ${replace} returning id`,
      [bucket, name, mime, bytes]);
    if (!saved.rows.length) return fileError(409, "Duplicate", "The resource already exists");
    return json({ Id: saved.rows[0].id, Key: `${bucket}/${name}` });
  }

  async function send(bucket: string, name: string, download: string | null): Promise<Response> {
    const { rows } = await db.query<{ bytes: Uint8Array; mime: string }>("select bytes, mime from local.files where bucket = $1 and name = $2", [bucket, name]);
    if (!rows.length) return fileError(404, "not_found", "Object not found");
    const headers: Record<string, string> = { "content-type": rows[0].mime };
    if (download !== null) headers["content-disposition"] = `attachment; filename*=UTF-8''${encodeURIComponent(download || name.split("/").pop()!)}`;
    return new Response(new Uint8Array(rows[0].bytes), { headers });
  }

  async function files(req: Request, path: string, q: URLSearchParams): Promise<Response> {
    const link = /^(upload\/sign|sign)\/([^/]+)\/(.+)$/.exec(path);
    const token = q.get("token");
    if (link && token) {
      // A signed link: the token names the one file and what may be done with it.
      const claims = verify(token, link[1], secret);
      if (claims?.bucket !== link[2] || claims.name !== link[3]) return fileError(400, "InvalidJWT", "the link is wrong or too old");
      if (link[1] === "sign" && req.method === "GET") return send(link[2], link[3], q.get("download"));
      if (link[1] === "upload/sign" && req.method === "PUT") return store(req, link[2], link[3], claims.upsert === true);
    }
    if (caller(req).role !== "service_role") return fileError(403, "Unauthorized", "new row violates row-level security policy");
    const replace = req.headers.get("x-upsert") === "true"; // for a link: decided when it is made, not when it is used
    if (link && req.method === "POST") {
      const seconds = link[1] === "sign" ? ((await req.json()) as { expiresIn: number }).expiresIn : 2 * HOUR;
      const url = `/object/${link[1]}/${link[2]}/${encodeURI(link[3])}?token=${sign({ use: link[1], bucket: link[2], name: link[3], upsert: replace }, seconds, secret)}`;
      return json(link[1] === "sign" ? { signedURL: url } : { url });
    }
    const list = /^list\/([^/]+)$/.exec(path);
    if (list && req.method === "POST") {
      const { prefix = "", limit = 100, offset = 0, sortBy } = (await req.json()) as {
        prefix?: string; limit?: number; offset?: number; sortBy?: { column: string; order?: string };
      };
      const base = prefix.replace(/\/$/, "");
      const { rows } = await db.query(
        `select distinct on (entry) entry as name, case when folder then null else id end as id,
                case when folder then null else to_json(created_at) end as created_at
           from (select id, created_at, split_part(rest, '/', 1) as entry, position('/' in rest) > 0 as folder
                   from (select id, created_at, substr(name, $2) as rest from local.files where bucket = $1 and starts_with(name, $3)) a) b`,
        [list[1], base ? base.length + 2 : 1, base ? `${base}/` : ""]);
      const by = (sortBy?.column ?? "name") as "name";
      const sorted = (rows as Record<"name", string>[]).sort((a, b) => String(a[by]).localeCompare(String(b[by])));
      return json((sortBy?.order === "desc" ? sorted.reverse() : sorted).slice(offset, offset + limit));
    }
    const [bucket, ...rest] = path.split("/");
    const name = rest.join("/");
    if (!name && req.method === "DELETE") {
      const { prefixes } = (await req.json()) as { prefixes: string[] };
      return json((await db.query("delete from local.files where bucket = $1 and name = any($2) returning name", [bucket, prefixes])).rows);
    }
    if (name && req.method === "GET") return send(bucket, name, null);
    if (name && (req.method === "POST" || req.method === "PUT")) return store(req, bucket, name, replace);
    return fileError(404, "not_found", `this stand-in has no ${req.method} object/${path}`);
  }

  // ----- requests -----

  async function route(req: Request): Promise<Response> {
    const url = new URL(req.url);
    const q = url.searchParams;
    if (req.method === "OPTIONS") return new Response(null, { status: 204 });
    const [, area, rest = ""] = /^\/(rest\/v1\/rpc|rest\/v1|auth\/v1|storage\/v1\/object)\/(.*)$/.exec(decodeURIComponent(url.pathname)) ?? [];
    if (area === "rest/v1/rpc") return rpc(req, rest, q);
    if (area === "rest/v1") return table(req, rest, q);
    if (area === "auth/v1") return auth(req, rest, q);
    if (area === "storage/v1/object") return files(req, rest, q);
    throw new Refused(404, "not_found", `this stand-in has no ${url.pathname}`);
  }

  async function answer(req: Request): Promise<Response> {
    try {
      return await route(req);
    } catch (err) {
      const e = err as Error & { code?: string; status?: number; detail?: string; details?: string; hint?: string };
      const code = e.code ?? "XX000";
      const status = e.status ?? (code === "42501" ? 403 : code === "23505" || code === "23503" ? 409 : /^[0-9A-Z]{5}$/.test(code) && e.code ? 400 : 500);
      if (status === 500) console.error("local supabase:", e);
      // PostgREST reads code and details, sign-in reads error_code and msg.
      return json({ code, error_code: code, message: e.message, msg: e.message, details: e.details ?? e.detail ?? null, hint: e.hint ?? null }, status);
    }
  }

  const server = createServer(async (req: IncomingMessage, res) => {
    const chunks: Buffer[] = [];
    for await (const chunk of req) chunks.push(chunk as Buffer);
    const response = await answer(new Request(new URL(req.url ?? "/", url), {
      method: req.method, headers: req.headers as Record<string, string>, body: chunks.length ? new Uint8Array(Buffer.concat(chunks)) : undefined,
    }));
    res.writeHead(response.status, { ...Object.fromEntries(response.headers), ...CORS });
    res.end(Buffer.from(await response.arrayBuffer()));
  });
  await new Promise<void>((ok, bad) => server.once("error", bad).listen(port, "127.0.0.1", ok));
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  return {
    url,
    db,
    close: async () => {
      server.closeAllConnections();
      await new Promise((ok) => server.close(ok));
      await db.close();
    },
  };
}

const SIGN_IN = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Local sign-in</title><style>
body{font:16px/1.5 system-ui,sans-serif;max-width:26rem;margin:12vh auto;padding:0 1.25rem;color:#1a1a1a}
a{display:block;padding:.8rem 1rem;margin:.6rem 0;border:1px solid #ccc;border-radius:.7rem;color:inherit;text-decoration:none;font-weight:600}
a:hover,a:focus-visible{background:#f3f3f3}small{display:block;font-weight:400;color:#666}
</style><h1>Local sign-in</h1><p>This is the copy on your computer. It stands in for Google, so pick a test user.</p><!--links--></html>`;
