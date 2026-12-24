import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowRight, ChevronDown } from "@/app/icons";
import type { FaqGroup } from "@/lib/faq";

/** The top of a public page other than the home page. */
export function PageTop({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="wrap arrive space-y-6 pt-16 pb-10 text-center sm:pt-28 sm:pb-16">
      <h1 className="display mx-auto max-w-[50rem]">{title}</h1>
      {children && <div className="lead mx-auto max-w-[36rem] text-balance">{children}</div>}
    </div>
  );
}

/** A section's title with a short text under it. */
export function SectionHead({ id, title, children }: { id?: string; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="mx-auto max-w-[46rem] space-y-5 text-center">
      <h2 id={id} className="section-title">
        {title}
      </h2>
      {children && <div className="lead mx-auto max-w-[34rem] text-balance">{children}</div>}
    </div>
  );
}

/** Questions that open in place. */
export function Questions({ items }: { items: FaqGroup["items"] }) {
  return (
    <div className="divide-y divide-line border-y border-line">
      {items.map((i) => (
        <details key={i.q} className="group">
          <summary className="flex list-none items-center justify-between gap-6 py-5 text-lg font-semibold tracking-[-0.01em] [&::-webkit-details-marker]:hidden">
            {i.q}
            <ChevronDown
              width={20}
              height={20}
              className="shrink-0 text-fg-3 transition-transform duration-200 ease-(--ease-out) group-open:rotate-180"
            />
          </summary>
          <p className="max-w-[42rem] pb-6 text-[17px] leading-7 text-fg-2">{i.a}</p>
        </details>
      ))}
    </div>
  );
}

const TILES = ["14%", "Q3 2026", "Chattogram", "BDT 4.2 crore", "350", "301", "2,140", "Table 2", "Clause 7", "30 days"];
const TILE_COLORS = ["bg-lilac", "bg-cream", "bg-leaf", "bg-honey", "bg-ember"];

/** The last word on a page, on a wall of the kind of facts that must not change. */
export function Closing({ second = { href: "/pricing", label: "See the price" } }: { second?: { href: string; label: string } }) {
  return (
    <section aria-labelledby="closing" className="relative overflow-hidden">
      <div
        aria-hidden="true"
        className="absolute inset-0 flex flex-col justify-center gap-3 [mask-image:linear-gradient(transparent,black_22%,black_78%,transparent)]"
      >
        {[0, 1, 2, 3, 4, 5].map((row) => (
          <div key={row} className={`flex w-max gap-3 ${row % 2 ? "-ml-24" : "-ml-6"}`}>
            {Array.from({ length: 22 }, (_, i) => (
              <span
                key={i}
                className={`figure flex h-20 items-center rounded-2xl px-7 text-2xl font-semibold tracking-[-0.03em] text-night ${TILE_COLORS[(i * 2 + row * 3) % TILE_COLORS.length]}`}
              >
                {TILES[(i * 3 + row * 7) % TILES.length]}
              </span>
            ))}
          </div>
        ))}
      </div>
      <div className="wrap relative flex min-h-[36rem] items-center justify-center py-16">
        <div className="flex h-95 max-w-[46rem] flex-col items-center justify-center gap-8 rounded-[32px] bg-page px-6 text-center sm:px-16">
          <h2 id="closing" className="section-title">
            Have a report that has to be right?
          </h2>
          <div className="flex flex-wrap justify-center gap-3">
            <Link href="/new" className="btn btn-lg">
              Start an order
              <ArrowRight width={18} height={18} strokeWidth={2} />
            </Link>
            <Link href={second.href} className="btn-quiet btn-lg">
              {second.label}
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
