"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ComponentType, type MouseEvent, type ReactNode, type SVGProps } from "react";
import { signOut } from "@/app/actions";
import { ClipboardCheck, FileText, Help, LogOut, Menu, PanelLeft, Plus, Sliders, X } from "@/app/icons";
import { Mark } from "@/app/ui";
import { PANEL_COOKIE } from "@/lib/nav";
import type { Tone } from "@/lib/orders";
import { SITE } from "@/lib/site";

type Group = { title: string; orders: { id: string; name: string; code: string; status: string; tone: Tone }[] };
/** A null count or list: it could not be read. It must not look like "nothing waits". */
type Queue = { id: string; title: string; count: number | null };
type Props = { email: string; groups: Group[] | null; queues: Queue[] | null; startOpen: boolean };
type Section = { href: string; label: string; Icon: ComponentType<SVGProps<SVGSVGElement>>; current: boolean; count?: number };

const RAIL = "sticky top-0 hidden h-dvh shrink-0 border-r border-line bg-frame md:flex";

/** The sidebar's place before it has loaded, so the page beside it doesn't jump. */
export function SidebarFrame() {
  return (
    <>
      <div className={`${RAIL} w-[19.5rem]`} />
      <div className="h-14 border-b border-line bg-frame md:hidden" />
    </>
  );
}

/** A strip of sections and, beside it, the open section's list. The list folds away (Ctrl or ⌘ B); the strip stays. */
export function Sidebar({ email, groups, queues, startOpen }: Props) {
  const path = usePathname();
  const [open, setOpen] = useState(startOpen);
  const drawer = useRef<HTMLDialogElement>(null);
  const inAdmin = path === "/admin" || path.startsWith("/admin/");
  const toCheck = queues?.filter((q) => q.id !== "progress").reduce((n, q) => n + (q.count ?? 0), 0);

  function toggle() {
    document.cookie = `${PANEL_COOKIE}=${open ? "closed" : "open"}; path=/; max-age=31536000; samesite=lax`;
    setOpen(!open);
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key.toLowerCase() !== "b" || !(e.metaKey || e.ctrlKey) || e.shiftKey || e.altKey) return;
      if (e.target instanceof HTMLElement && e.target.closest("input, textarea")) return;
      e.preventDefault();
      toggle();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const sections: Section[] = [
    { href: "/new", label: "New", Icon: Plus, current: path === "/new" },
    { href: "/orders", label: "Orders", Icon: FileText, current: path === "/orders" || path.startsWith("/orders/") },
  ];
  if (queues) {
    sections.push(
      {
        href: "/admin",
        label: "Review",
        Icon: ClipboardCheck,
        current: inAdmin && path !== "/admin/settings",
        count: toCheck,
      },
      { href: "/admin/settings", label: "Settings", Icon: Sliders, current: path === "/admin/settings" },
    );
  }
  const panel = inAdmin && queues ? <QueuePanel queues={queues} /> : <OrderPanel groups={groups} path={path} />;
  const title = inAdmin && queues ? "Review" : "Orders";
  const closeOnLink = (e: MouseEvent) => {
    if (e.target instanceof Element && e.target.closest("a")) drawer.current?.close();
  };

  return (
    <>
      <aside aria-label="Sidebar" className={RAIL}>
        <div className="flex w-16 flex-col items-center py-2">
          <Link href="/" aria-label={`${SITE.name} home page`} className="flex h-12 items-center rounded-lg">
            <Mark />
          </Link>
          <nav aria-label="Sections" className="flex w-full flex-1 flex-col items-center gap-1 pt-1">
            {!open && (
              <button type="button" onClick={toggle} aria-label="Show the list" title="Show the list (Ctrl B)" className={RAIL_BUTTON}>
                <PanelLeft width={20} height={20} />
              </button>
            )}
            {sections.map((s) => (
              <RailLink key={s.href} {...s} />
            ))}
          </nav>
          <RailLink href="/faq" label="Help" Icon={Help} current={false} />
          <button
            type="button"
            popoverTarget="account"
            aria-label="Your account"
            className="mt-2 flex size-9 items-center justify-center rounded-full bg-select text-sm font-semibold text-fg uppercase"
          >
            {email.slice(0, 1) || "?"}
          </button>
          <div
            id="account"
            popover="auto"
            className="fixed bottom-3 left-[4.5rem] w-64 rounded-2xl border border-line bg-surface p-1.5 text-sm text-fg shadow-(--shadow-menu)"
          >
            <Account email={email} />
          </div>
        </div>

        <div
          inert={!open}
          className={`overflow-hidden transition-[width,visibility] duration-300 ease-(--ease-out) ${open ? "w-[15.5rem]" : "invisible w-0"}`}
        >
          <div className="flex h-full w-[15.5rem] flex-col border-l border-line">
            <div className="flex h-14 shrink-0 items-center justify-between pr-2.5 pl-4">
              <p className="font-semibold tracking-[-0.01em]">{title}</p>
              <button type="button" onClick={toggle} aria-label="Hide the list" title="Hide the list (Ctrl B)" className={RAIL_BUTTON}>
                <PanelLeft width={18} height={18} />
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-4">{panel}</div>
          </div>
        </div>
      </aside>

      <header className="sticky top-0 z-20 flex h-14 items-center gap-1 border-b border-line bg-frame px-2.5 md:hidden">
        <button type="button" onClick={() => drawer.current?.showModal()} aria-label="Open the menu" className={`${RAIL_BUTTON} size-11`}>
          <Menu width={20} height={20} />
        </button>
        <Link href="/orders" className="flex items-center gap-2 font-semibold tracking-[-0.01em]">
          <Mark size={24} />
          {SITE.name}
        </Link>
      </header>
      <dialog
        ref={drawer}
        aria-label="Menu"
        onClick={(e) => {
          if (e.target === e.currentTarget) e.currentTarget.close();
          else closeOnLink(e);
        }}
        className="drawer fixed inset-y-0 left-0 m-0 h-dvh w-[18rem] border-r border-line bg-frame p-0 text-fg md:hidden"
      >
        <div className="flex h-full flex-col">
          <div className="flex h-14 shrink-0 items-center justify-between pr-2 pl-4">
            <Mark />
            <button type="button" onClick={() => drawer.current?.close()} aria-label="Close the menu" className={`${RAIL_BUTTON} size-11`}>
              <X width={20} height={20} />
            </button>
          </div>
          <nav aria-label="Sections" className="space-y-px px-2">
            {sections.map(({ href, label, Icon, current, count }) => (
              <Link key={href} href={href} aria-current={current ? "page" : undefined} className={`${ROW} h-11 ${current ? "bg-select" : ""}`}>
                <Icon width={18} height={18} />
                {label === "New" ? "New order" : label}
                {!!count && <Count n={count} />}
              </Link>
            ))}
            <Link href="/faq" className={`${ROW} h-11`}>
              <Help width={18} height={18} />
              Help
            </Link>
          </nav>
          <div className="mt-3 min-h-0 flex-1 overflow-y-auto border-t border-line px-2 pt-3">{panel}</div>
          <div className="border-t border-line p-2">
            <Account email={email} />
          </div>
        </div>
      </dialog>
    </>
  );
}

const RAIL_BUTTON =
  "flex size-9 shrink-0 items-center justify-center rounded-lg text-fg-2 transition-colors duration-150 hover:bg-fg/5 hover:text-fg";
const ROW =
  "flex min-h-9 items-center gap-2.5 rounded-(--radius-control) px-2.5 text-sm font-medium transition-colors duration-150 hover:bg-fg/5";

function RailLink({ href, label, Icon, current, count }: Section) {
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={`group relative flex w-full flex-col items-center gap-0.5 rounded-lg py-1 text-[11.5px] leading-tight font-medium transition-colors duration-150 hover:text-fg ${
        current ? "text-fg" : "text-fg-2"
      }`}
    >
      <span
        className={`flex size-9 items-center justify-center rounded-xl transition-colors duration-150 ${
          current ? "bg-select" : "group-hover:bg-fg/5"
        }`}
      >
        <Icon width={20} height={20} />
      </span>
      {label}
      {!!count && (
        <span className="absolute top-0 right-2 flex h-4 min-w-4 items-center justify-center rounded-full bg-ink px-1 text-[10px] font-semibold text-ink-fg tabular-nums">
          {count}
          <span className="sr-only"> waiting</span>
        </span>
      )}
    </Link>
  );
}

function Count({ n }: { n: number | null }) {
  return (
    <span className="ml-auto text-[13px] text-fg-3 tabular-nums">
      {n ?? (
        <>
          <span aria-hidden="true">?</span>
          <span className="sr-only">unknown</span>
        </>
      )}
    </span>
  );
}

function GroupTitle({ children }: { children: ReactNode }) {
  return <p className="px-2.5 pb-1 text-xs text-fg-3">{children}</p>;
}

const DOT: Record<Tone, string> = {
  wait: "bg-warn",
  check: "bg-busy",
  work: "bg-busy",
  done: "bg-ok",
  closed: "bg-fg-3/60",
};

function OrderPanel({ groups, path }: { groups: Group[] | null; path: string }) {
  if (!groups) {
    return <p className="px-2.5 text-sm text-fg-3">We couldn’t load your orders. Refresh the page.</p>;
  }
  if (groups.length === 0) {
    return <p className="px-2.5 text-sm text-fg-3">Your orders will be listed here.</p>;
  }
  return (
    <nav aria-label="Your orders" className="space-y-5">
      {groups.map((g) => (
        <div key={g.title}>
          <GroupTitle>{g.title}</GroupTitle>
          <ul className="space-y-px">
            {g.orders.map((o) => {
              const current = path === `/orders/${o.id}`;
              return (
                <li key={o.id}>
                  <Link
                    href={`/orders/${o.id}`}
                    aria-current={current ? "page" : undefined}
                    title={`${o.name}, ${o.status}`}
                    className={`${ROW} ${current ? "bg-select" : ""}`}
                  >
                    <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOT[o.tone]}`} />
                    <span className="min-w-0 truncate">{o.name}</span>
                    <span className="sr-only">
                      , {o.status}, {o.code}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function QueuePanel({ queues }: { queues: Queue[] }) {
  return (
    <nav aria-label="Queues">
      <GroupTitle>Queues</GroupTitle>
      <ul className="space-y-px">
        {queues.map((q) => (
          <li key={q.id}>
            <Link href={`/admin#${q.id}`} className={ROW}>
              {q.title}
              <Count n={q.count} />
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function Account({ email }: { email: string }) {
  return (
    <>
      <p className="truncate px-2.5 pt-1.5 pb-2 text-[13px] text-fg-3">{email}</p>
      <form action={signOut}>
        <button type="submit" className={`${ROW} h-10 w-full`}>
          <LogOut />
          Sign out
        </button>
      </form>
    </>
  );
}
