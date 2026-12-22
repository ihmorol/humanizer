import type { Metadata } from "next";
import { REFUNDS, REFUNDS_UPDATED } from "@/lib/legal";
import { LegalArticle } from "../legal-article";

export const metadata: Metadata = { title: "Refunds", description: "When we refund an order and how the money comes back." };

export default function RefundsPage() {
  return <LegalArticle title="Refunds" sections={REFUNDS} updated={REFUNDS_UPDATED} contactLead="Questions about a refund:" />;
}
