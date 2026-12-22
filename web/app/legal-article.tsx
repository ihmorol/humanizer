import { UPDATED, type Section } from "@/lib/legal";
import { SITE } from "@/lib/site";

/** Privacy policy and terms: one readable column. */
export function LegalArticle({ title, sections, contactLead }: { title: string; sections: Section[]; contactLead: string }) {
  return (
    <article className="slab mx-auto max-w-[50rem] space-y-10 p-6 sm:p-12">
      <header className="space-y-2">
        <h1 className="page-title">{title}</h1>
        <p className="text-sm text-fg-3">Last updated {UPDATED}</p>
      </header>
      {sections.map((s) => (
        <section key={s.title} className="space-y-3">
          <h2 className="text-xl">{s.title}</h2>
          {s.body.map((p) => (
            <p key={p} className="leading-7 text-fg-2">
              {p}
            </p>
          ))}
        </section>
      ))}
      {SITE.contact && (
        <p className="border-t border-line pt-6 leading-7 text-fg-2">
          {contactLead}{" "}
          <a href={`mailto:${SITE.contact}`} className="link">
            {SITE.contact}
          </a>
        </p>
      )}
    </article>
  );
}
