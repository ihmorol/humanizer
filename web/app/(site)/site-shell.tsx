import Link from "next/link";
import { Suspense, type ReactNode } from "react";
import { Mark } from "@/app/ui";
import { FOOTER, SITE_NAV } from "@/lib/nav";
import { RETENTION_DAYS } from "@/lib/orders";
import { SITE } from "@/lib/site";
import { Account } from "./header";
import { SiteMenu } from "./site-menu";

/** Header and footer of every page outside the app. */
export function SiteShell({ children }: { children: ReactNode }) {
  return (
    <div className="site flex min-h-dvh flex-col">
      <header className="bg-tint">
        <div className="wrap flex h-18 items-center gap-6 lg:h-20">
          <Link href="/" className="mr-auto flex items-center gap-2.5 text-[21px] font-semibold tracking-[-0.03em] lg:mr-0">
            <Mark size={30} />
            {SITE.name}
          </Link>
          <nav aria-label="Main" className="mx-auto hidden items-center gap-8 text-[15px] lg:flex">
            {SITE_NAV.map((l) => (
              <Link key={l.href} href={l.href} className="underline decoration-transparent transition-colors duration-150 hover:decoration-fg">
                {l.label}
              </Link>
            ))}
          </nav>
          <Suspense
            fallback={
              <Link href="/new" className="btn">
                Start an order
              </Link>
            }
          >
            <Account />
          </Suspense>
          <SiteMenu />
        </div>
      </header>
      <main id="main" className="flex-1">
        {children}
      </main>
      <footer>
        <div className="wrap grid gap-x-8 grid-cols-2 gap-y-10 py-14 sm:grid-cols-3 lg:grid-cols-[minmax(0,1.6fr)_repeat(3,minmax(0,1fr))]">
          <div className="col-span-2 space-y-4 sm:col-span-3 lg:col-span-1">
            <p className="flex items-center gap-2.5 text-[21px] font-semibold tracking-[-0.03em]">
              <Mark size={30} />
              {SITE.name}
            </p>
            <p className="max-w-[19rem] text-[15px] text-fg-3">Business documents that read human, with every figure kept.</p>
          </div>
          {FOOTER.map((g) => (
            <nav key={g.title} aria-label={g.title}>
              <p className="text-sm font-semibold">{g.title}</p>
              <ul className="mt-3 space-y-2.5 text-[15px] text-fg-2">
                {g.links.map((l) => (
                  <li key={l.href}>
                    <Link href={l.href} className="transition-colors duration-150 hover:text-fg hover:underline">
                      {l.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>
        <div className="wrap">
          <div className="flex flex-wrap justify-between gap-x-8 gap-y-2 border-t border-line py-6 text-sm text-fg-3">
            <p>For business writing only. Not for graded academic work.</p>
            <p>Files are deleted {RETENTION_DAYS} days after each order.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
