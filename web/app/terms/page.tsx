import type { Metadata } from "next";
import { TERMS, UPDATED } from "@/lib/legal";
import { SITE } from "@/lib/site";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return (
    <article className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">Terms of service</h1>
      {TERMS.map((s) => (
        <section key={s.title} className="space-y-2">
          <h2 className="text-lg font-semibold">{s.title}</h2>
          {s.body.map((p) => (
            <p key={p} className="text-zinc-700">
              {p}
            </p>
          ))}
        </section>
      ))}
      {SITE.contact && (
        <p className="text-zinc-700">
          Contact: <a href={`mailto:${SITE.contact}`} className="underline">{SITE.contact}</a>.
        </p>
      )}
      <p className="text-sm text-zinc-500">Last updated {UPDATED}.</p>
    </article>
  );
}
