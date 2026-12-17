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
        className="flex gap-6 border-b border-line pb-3 text-sm [&_[aria-current=page]]:underline [&_[aria-current=page]]:decoration-accent [&_[aria-current=page]]:decoration-[1.5px] [&_[aria-current=page]]:underline-offset-[17px]"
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
