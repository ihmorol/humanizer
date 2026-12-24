import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";
import { LoadingRows } from "@/app/ui";
import { requireAdmin } from "@/lib/auth";

export const metadata: Metadata = { title: "Admin" };

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<LoadingRows />}>
      <AdminOnly>{children}</AdminOnly>
    </Suspense>
  );
}

/** The "not found" page for everyone else. Each page checks again before it reads anything. */
async function AdminOnly({ children }: { children: ReactNode }) {
  await requireAdmin();
  return children;
}
