import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { isAdmin } from "@/lib/auth";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<p className="text-zinc-600">Loading…</p>}>
      <AdminOnly>{children}</AdminOnly>
    </Suspense>
  );
}

/** Hides admin pages from everyone else. The database checks admin rights again on every read and change. */
async function AdminOnly({ children }: { children: ReactNode }) {
  if (!(await isAdmin())) notFound();
  return (
    <div className="space-y-6">
      <nav aria-label="Admin" className="flex gap-4 text-sm font-medium">
        <Link href="/admin">Queues</Link>
        <Link href="/admin/settings">Settings</Link>
      </nav>
      {children}
    </div>
  );
}
