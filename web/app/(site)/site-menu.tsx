"use client";

import Link from "next/link";
import { useRef } from "react";
import { Menu } from "@/app/icons";
import { SITE_NAV } from "@/lib/nav";

/** The site header's links on narrow screens. */
export function SiteMenu() {
  const menu = useRef<HTMLDivElement>(null);
  return (
    <>
      <button
        type="button"
        popoverTarget="site-menu"
        aria-label="Menu"
        className="-mr-2.5 flex size-11 items-center justify-center lg:hidden"
      >
        <Menu width={22} height={22} />
      </button>
      <div
        ref={menu}
        id="site-menu"
        popover="auto"
        onClick={(e) => e.target instanceof Element && e.target.closest("a") && menu.current?.hidePopover()}
        className="fixed top-18 right-0 left-0 w-full border-b border-line bg-surface px-5 pt-2 pb-5 text-fg shadow-(--shadow-menu) sm:px-7 lg:hidden"
      >
        <nav aria-label="Menu" className="divide-y divide-line text-lg font-medium">
          {[...SITE_NAV, { href: "/contact", label: "Contact" }, { href: "/login", label: "Sign in" }].map((l) => (
            <Link key={l.href} href={l.href} className="block py-3.5">
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </>
  );
}
