import type { Metadata } from "next";
import { TERMS, TERMS_UPDATED } from "@/lib/legal";
import { LegalArticle } from "../legal-article";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return <LegalArticle title="Terms of service" sections={TERMS} updated={TERMS_UPDATED} contactLead="Questions about these terms:" />;
}
