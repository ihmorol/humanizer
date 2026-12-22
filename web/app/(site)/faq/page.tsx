import type { Metadata } from "next";
import Link from "next/link";
import { FAQ } from "@/lib/faq";
import { Closing, PageTop, Questions } from "../parts";

export const metadata: Metadata = { title: "Questions", description: "The result, ordering and paying, and your document." };

export default function Faq() {
  return (
    <>
      <PageTop title="Questions">
        <p>
          Not here?{" "}
          <Link href="/contact" className="link">
            Write to us
          </Link>
          .
        </p>
      </PageTop>
      <div className="wrap space-y-16 py-16 sm:space-y-20 sm:py-24">
        {FAQ.map((g) => (
          <section key={g.title} aria-label={g.title} className="grid gap-x-16 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <h2 className="text-[30px] leading-tight font-medium tracking-[-0.045em]">{g.title}</h2>
            <Questions items={g.items} />
          </section>
        ))}
      </div>
      <Closing />
    </>
  );
}
