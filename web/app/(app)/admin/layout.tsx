import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { LoadingRows } from "@/app/ui";
import { isAdmin } from "@/lib/auth";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<LoadingRows />}>
      <AdminOnly>{children}</AdminOnly>
    </Suspense>
  );
}

/** Hides admin pages from everyone else. The database checks admin rights again on every read and change. */
async function AdminOnly({ children }: { children: ReactNode }) {
  if (!(await isAdmin())) notFound();
  return children;
}
