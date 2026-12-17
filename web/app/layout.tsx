import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";
import { RETENTION_DAYS } from "@/lib/orders";
import { SITE } from "@/lib/site";
import { Header } from "./header";
import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist-sans" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: { default: SITE.name, template: `%s · ${SITE.name}` },
  description: SITE.tagline,
};

export const viewport: Viewport = { themeColor: "#141415", colorScheme: "dark" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        <header className="border-b border-line">
          <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-2 px-5 py-3 sm:px-8">
            <Link href="/" className="text-[15px] font-medium tracking-[-0.01em]">
              {SITE.name}
            </Link>
            <Suspense fallback={null}>
              <Header />
            </Suspense>
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-5 py-10 sm:px-8 sm:py-14">
          {children}
        </main>
        <footer className="border-t border-line">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-3 px-5 py-6 text-sm text-fg-3 sm:px-8">
            <p>
              Business documents only. Files are deleted {RETENTION_DAYS} days after each order.
            </p>
            <nav aria-label="Legal" className="flex flex-wrap gap-x-6 gap-y-2">
              <Link href="/privacy" className="hover:text-fg">
                Privacy
              </Link>
              <Link href="/terms" className="hover:text-fg">
                Terms
              </Link>
              {SITE.contact && (
                <a href={`mailto:${SITE.contact}`} className="hover:text-fg">
                  {SITE.contact}
                </a>
              )}
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
