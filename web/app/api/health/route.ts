import { cacheLife } from "next/cache";
import { connection } from "next/server";
import { mailProblem, waitsForWorker, workerProblem, type Problem } from "@/lib/health";
import { getSettings } from "@/lib/settings";
import { adminClient, isConfigured } from "@/lib/supabase/admin";

/** For an uptime monitor: 200 while all is well, 503 when the worker has been silent too long or its emails
 * don't go out. The worker sends all our emails, so it can't tell anybody about either. .github/workflows/watch.yml
 * asks here once an hour, and vercel.json four times a day. Each time the database is read, so a free Supabase
 * project, which is paused after a week with hardly any requests, stays awake. */
export async function GET() {
  await connection();
  const problem = isConfigured() ? await look() : "not_configured";
  return Response.json({ ok: !problem, problem }, { status: problem ? 503 : 200, headers: { "Cache-Control": "no-store" } });
}

/** Asks the database once a minute at most, however often somebody calls. */
async function look(): Promise<Problem | null> {
  "use cache";
  cacheLife({ stale: 60, revalidate: 60, expire: 300 });
  const db = adminClient();
  const [seen, open, notices, settings] = await Promise.all([
    db.from("worker_seen").select("seen_at").limit(1),
    db.from("orders").select("status, pause_reason").in("status", ["paid", "processing"]),
    db.from("notices").select("created_at").is("closed_at", null).order("id").limit(1),
    getSettings(db).catch(() => null),
  ]);
  if (seen.error || open.error || notices.error || !settings) return "database";
  const now = new Date();
  const silent = workerProblem(
    {
      seenAt: seen.data[0]?.seen_at ?? null,
      ...waitsForWorker(open.data, notices.data.length > 0, settings.automatic),
    },
    now,
  );
  return silent ?? mailProblem(notices.data[0]?.created_at ?? null, now);
}
