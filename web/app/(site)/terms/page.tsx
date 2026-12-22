import type { Metadata } from "next";
import { TERMS, UPDATED } from "@/lib/legal";
import { LegalArticle } from "../legal-article";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  return <LegalArticle title="Terms of service" sections={TERMS} updated={UPDATED} contactLead="Questions about these terms:" />;
}
