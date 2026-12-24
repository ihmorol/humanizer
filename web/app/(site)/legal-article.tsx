import type { Section } from "@/lib/legal";
import { SITE } from "@/lib/site";
import { PageTop } from "./parts";

const anchor = (title: string) => title.toLowerCase().replace(/[^a-z0-9]+/g, "-");

/** Privacy, terms and refunds: the sections listed on the left, one readable column on the right. */
export function LegalArticle({
  title,
  sections,
  updated,
  contactLead,
}: {
  title: string;
  sections: Section[];
  updated: string;
  contactLead: string;
}) {
  return (
    <>
      <PageTop title={title}>
        <p className="text-base text-fg-3">Last updated {updated}</p>
      </PageTop>
      <div className="wrap grid gap-x-16 gap-y-10 py-14 sm:py-20 lg:grid-cols-[16rem_minmax(0,44rem)]">
        <nav aria-label="On this page" className="hidden text-[15px] lg:block">
          <ul className="sticky top-8 space-y-2.5 border-l border-line pl-5 text-fg-2">
            {sections.map((s) => (
              <li key={s.title}>
                <a href={`#${anchor(s.title)}`} className="transition-colors duration-150 hover:text-fg hover:underline">
                  {s.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <article className="space-y-12">
          {sections.map((s) => (
            <section key={s.title} id={anchor(s.title)} className="scroll-mt-8 space-y-3.5">
              <h2 className="text-2xl tracking-[-0.025em]">{s.title}</h2>
              {s.body.map((p) => (
                <p key={p} className="text-[17px] leading-[1.7] text-fg-2">
                  {p}
                </p>
              ))}
            </section>
          ))}
          {SITE.contact && (
            <p className="border-t border-line pt-7 text-fg-2">
              {contactLead}{" "}
              <a href={`mailto:${SITE.contact}`} className="link">
                {SITE.contact}
              </a>
            </p>
          )}
        </article>
      </div>
    </>
  );
}
