import Link from "next/link";
import type { ReactNode } from "react";
import { ArrowRight, ChevronDown } from "@/app/icons";
import type { FaqGroup } from "@/lib/faq";

/** The top of a public page other than the home page. */
export function PageTop({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="bg-tint">
      <div className="wrap arrive space-y-5 pt-14 pb-14 sm:pt-20 sm:pb-18">
        <h1 className="display max-w-[46rem]">{title}</h1>
        {children && <div className="lead max-w-[38rem]">{children}</div>}
      </div>
    </div>
  );
}

/** Title on the left, a short text on the right, as every section opens. */
export function SectionHead({ id, title, children }: { id?: string; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-4">
      <h2 id={id} className="section-title max-w-[36rem]">
        {title}
      </h2>
      {children && <div className="lead max-w-[25rem]">{children}</div>}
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

/** The last word on a page: start, or see the price. */
export function Closing() {
  return (
    <section aria-labelledby="closing" className="aura">
      <div className="wrap flex flex-col items-center gap-8 py-24 text-center sm:py-32">
        <h2 id="closing" className="display max-w-[42rem]">
          Have a report that has to be right?
        </h2>
        <div className="flex flex-wrap justify-center gap-3">
          <Link href="/new" className="btn btn-lg">
            Start an order
            <ArrowRight width={18} height={18} strokeWidth={2} />
          </Link>
          <Link href="/pricing" className="btn-quiet btn-lg">
            See the price
          </Link>
        </div>
      </div>
    </section>
  );
}
