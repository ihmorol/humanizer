import type { Metadata } from "next";
import { PRIVACY, PRIVACY_UPDATED } from "@/lib/legal";
import { LegalArticle } from "../legal-article";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  return (
    <LegalArticle
      title="Privacy policy"
      sections={PRIVACY}
      updated={PRIVACY_UPDATED}
      contactLead="Questions, or a request to delete your data sooner:"
    />
  );
}
