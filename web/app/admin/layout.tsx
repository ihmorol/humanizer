import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { NavLink } from "@/app/client-ui";
import { isAdmin } from "@/lib/auth";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-fg-3">Loading…</p>}>
      <AdminOnly>{children}</AdminOnly>
    </Suspense>
  );
}

/** Hides admin pages from everyone else. The database checks admin rights again on every read and change. */
async function AdminOnly({ children }: { children: ReactNode }) {
  if (!(await isAdmin())) notFound();
  return (
    <div className="space-y-10">
      <nav
        aria-label="Admin"
        className="tray inline-flex gap-1 p-1 text-[15px] [&_[aria-current=page]]:bg-surface [&_[aria-current=page]]:shadow-(--shadow-chip)"
      >
        <NavLink href="/admin" exact>
          Queues
        </NavLink>
        <NavLink href="/admin/settings">Settings</NavLink>
      </nav>
      {children}
    </div>
  );
}
