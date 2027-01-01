/** `npm run local`: the whole product on this computer, with no account and no outside service.
 *
 *   http://localhost:3000        the web app; sign in as a test customer or the test operator
 *   http://127.0.0.1:54321       the Supabase stand-in (local/supabase.ts)
 *   the practice worker          deletes old files and writes the emails (worker/practice.py)
 *
 * This is version 1: the operator uploads each finished document. `npm run local -- --automatic` shows
 * version 2, where the practice worker also humanizes the paid orders, with simulated copies.
 *
 * Everything it keeps is in ~/humanizer-local. Delete that folder to start again.
 */
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, openSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { findPython } from "./python.ts";
import { startLocal, USERS } from "./supabase.ts";

const WEB = fileURLToPath(new URL("../", import.meta.url));
const HOME = process.env.HUMANIZER_LOCAL ?? join(homedir(), "humanizer-local");
const PORT = process.env.PORT ?? "3000";
const SITE = `http://localhost:${PORT}`;
const PUBLISHABLE = "sb_publishable_local";
const AUTOMATIC = process.argv.includes("--automatic");

mkdirSync(HOME, { recursive: true });
const keyFile = join(HOME, "secret_key");
if (!existsSync(keyFile)) writeFileSync(keyFile, `sb_secret_${randomBytes(24).toString("hex")}`);
const secret = readFileSync(keyFile, "utf8").trim();

const local = await startLocal({ port: 54321, dir: join(HOME, "db"), publishable: PUBLISHABLE, secret });
// Open for orders from the first start. Change it at /admin/settings, as the operator.
const first = await local.db.query("insert into local.done values ('settings') on conflict do nothing returning name");
if (first.rows.length) {
  await local.db.exec(`update public.settings set value = '500' where key = 'price_per_1000_bdt';
    update public.settings set value = '"01700000000"' where key = 'bkash_number';`);
}

await local.db.query("update public.settings set value = $1 where key = 'automatic'", [JSON.stringify(AUTOMATIC)]);

const posix = (...parts: string[]) => JSON.stringify(join(HOME, ...parts).replaceAll("\\", "/"));
const config = join(HOME, "worker.toml");
writeFileSync(config, `# Written by npm run local at every start.
supabase_url = "${local.url}"
secret_key_file = ${posix("secret_key")}
jobs_dir = ${posix("jobs")}
site_url = "${SITE}"
operator_email = "${USERS.operator.email}"
mail_dir = ${posix("mail")}
`);

const children: ChildProcess[] = [];
function stop(code: number) {
  for (const c of children.splice(0)) {
    // On Windows, next and python start more processes: end the whole tree.
    if (process.platform === "win32" && c.pid) spawnSync("taskkill", ["/F", "/T", "/PID", String(c.pid)]);
    else c.kill();
  }
  void local.close().finally(() => process.exit(code));
}
process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));

function start(name: string, cmd: string, args: string[], cwd: string, env: Record<string, string>, stdio: "inherit" | number) {
  const child = spawn(cmd, args, { cwd, env: { ...process.env, ...env }, stdio: ["ignore", stdio, stdio] });
  children.push(child);
  child.on("error", (err) => console.error(`${name} did not start: ${err.message}`));
  child.on("exit", (code) => children.includes(child) && console.error(`${name} stopped (${code}).`));
}

start("The web app", process.execPath, [join(WEB, "node_modules/next/dist/bin/next"), "dev", "--hostname", "localhost", "--port", PORT], WEB, {
  // These win over .env.local, so a real project's keys are never used here.
  NEXT_PUBLIC_SUPABASE_URL: local.url,
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: PUBLISHABLE,
  SUPABASE_SECRET_KEY: secret,
  NEXT_PUBLIC_CONTACT_EMAIL: "help@example.com",
}, "inherit");

const log = join(HOME, "worker.log");
const root = fileURLToPath(new URL("../../", import.meta.url)).replace(/[\\/]$/, "");
const python = findPython(root);
if (python) {
  start("The practice worker", python,
    ["-X", "utf8", "-u", "-m", "worker.practice", "--config", config, "--every", "10"], root, {}, openSync(log, "a"));
} else {
  console.error(`
The practice worker did not start, so there are no emails${AUTOMATIC ? " and a paid order stays in the queue" : ""}: no Python here has the worker's packages.
In the project folder: python3 -m venv .venv, then .venv/bin/pip install -r worker/requirements.txt
(on Windows: python -m venv .venv, then .venv\\Scripts\\pip install -r worker\\requirements.txt)`);
}

console.log(`
Humanizer, the local copy
  Site       ${SITE}   (sign in as ${USERS.customer.email} or ${USERS.operator.email})
  Operator   ${SITE}/admin
  Worker     ${AUTOMATIC ? "a practice worker takes paid orders every 10 seconds. Its results are simulated." : "by hand: you upload the finished document on the order's page, as the operator."}
             Log: ${log}
  Emails     written as .eml files to ${join(HOME, "mail")}, never sent
  Data       ${HOME} (delete it to start again)
  Stop       Ctrl+C
`);
