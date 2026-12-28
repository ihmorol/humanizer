import { cacheLife } from "next/cache";
import { connection } from "next/server";
import { mailProblem, workerProblem, type Problem } from "@/lib/health";
import { adminClient, isConfigured } from "@/lib/supabase/admin";

/** For an uptime monitor: 200 while all is well, 503 when the worker has been silent too long or its emails
 * don't go out. The worker sends all our emails, so it can't tell anybody about either. .github/workflows/watch.yml asks here. */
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
  const [seen, open, notices] = await Promise.all([
    db.from("worker_seen").select("seen_at").limit(1),
    db.from("orders").select("status, pause_reason").in("status", ["paid", "processing"]),
    db.from("notices").select("created_at").is("closed_at", null).order("id").limit(1),
  ]);
  if (seen.error || open.error || notices.error) return "database";
  const now = new Date();
  const silent = workerProblem(
    {
      seenAt: seen.data[0]?.seen_at ?? null,
      waiting: open.data.length > 0 || notices.data.length > 0,
      busy: open.data.some((o) => o.status === "processing" && !o.pause_reason),
    },
    now,
  );
  return silent ?? mailProblem(notices.data[0]?.created_at ?? null, now);
}
