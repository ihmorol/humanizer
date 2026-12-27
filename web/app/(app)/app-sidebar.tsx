import { cookies } from "next/headers";
import { getUser, isAdmin } from "@/lib/auth";
import { PANEL_COOKIE } from "@/lib/nav";
import { orderCode, queueCounts, queuesFor, sidebarGroups, statusLabel, statusTone, type CustomerOrder } from "@/lib/orders";
import { getSettings } from "@/lib/settings";
import { createClient } from "@/lib/supabase/server";
import { Sidebar } from "./sidebar";

const RECENT = 20;

/** Reads what the sidebar lists: the customer's newest orders and, for the operator, how many wait in each queue. */
export async function AppSidebar() {
  const user = await getUser();
  if (!user) return null; // proxy.ts and requireUser() send signed-out visitors to the login page
  const supabase = await createClient();
  const [admin, own, open] = await Promise.all([
    isAdmin(),
    supabase
      .from("orders")
      .select("id, filename, status, trx_id, refund_bdt")
      .eq("user_id", user.id)
      .order("created_at", { ascending: false })
      .limit(RECENT),
    cookies().then((c) => c.get(PANEL_COOKIE)?.value !== "closed"),
  ]);
  const [waiting, automatic] = admin
    ? await Promise.all([
        supabase.rpc("admin_orders").select("status, trx_id, pause_reason").in("status", ["awaiting_payment", "paid", "processing", "review", "failed"]),
        getSettings(supabase).then((s) => s.automatic, () => null),
      ])
    : [null, null];
  const counts = waiting && automatic !== null ? queueCounts(waiting as unknown as Parameters<typeof queueCounts>[0], automatic) : null;
  const orders = own.data as unknown as Pick<CustomerOrder, "id" | "filename" | "status" | "trx_id" | "refund_bdt">[] | null;

  return (
    <Sidebar
      email={user.email ?? ""}
      startOpen={open}
      groups={orders && sidebarGroups(orders).map((g) => ({
        title: g.title,
        orders: g.orders.map((o) => ({
          id: o.id,
          name: o.filename,
          code: orderCode(o.id),
          status: statusLabel(o),
          tone: statusTone(o),
        })),
      }))}
      queues={admin ? queuesFor(automatic ?? false).map((q) => ({ ...q, count: counts ? counts[q.id] : null })) : null}
    />
  );
}
