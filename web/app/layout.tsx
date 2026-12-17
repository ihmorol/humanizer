import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { SITE } from "@/lib/site";
import { Header } from "./header";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: SITE.name, template: `%s · ${SITE.name}` },
  description: SITE.tagline,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col bg-zinc-50 text-zinc-900 antialiased">
        <header className="border-b border-zinc-200 bg-white">
          <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-4 py-3">
            <Link href="/" className="font-semibold">
              {SITE.name}
            </Link>
            <Suspense fallback={null}>
              <Header />
            </Suspense>
          </div>
        </header>
        <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10">{children}</main>
        <footer className="border-t border-zinc-200 bg-white">
          <div className="mx-auto flex max-w-4xl flex-wrap gap-4 px-4 py-4 text-sm text-zinc-600">
            <Link href="/privacy">Privacy</Link>
            <Link href="/terms">Terms</Link>
            {SITE.contact && <a href={`mailto:${SITE.contact}`}>{SITE.contact}</a>}
          </div>
        </footer>
      </body>
    </html>
  );
}
