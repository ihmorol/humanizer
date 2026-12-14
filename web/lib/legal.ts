import { RETENTION_DAYS } from "@/lib/orders";
import { SITE } from "@/lib/site";

export type Section = { title: string; body: string[] };

export const UPDATED = "14 December 2026";

export const PRIVACY: Section[] = [
  {
    title: "Who we are",
    body: [
      `${SITE.name} is a done-for-you service that rewrites business documents so they read naturally. This policy explains what we collect, where your documents go, and when we delete them.`,
    ],
  },
  {
    title: "What we collect",
    body: [
      "Your Google account name and email address, when you sign in. We never see your Google password.",
      "The documents you upload or paste, and the humanized result.",
      "Order details: word count, price, status, human score, and the bKash transaction ID (TrxID) you give us. We never see your bKash PIN or balance.",
    ],
  },
  {
    title: "Where your documents go",
    body: [
      "To do the work, the text of your document passes through two outside services. StealthWriter writes several rewritten versions of each part of your text and scores how human it reads. Anthropic’s Claude, an AI model, combines the best of those versions and checks every number, name and term against your original.",
      "The site runs on Vercel, and your files are kept in private cloud storage (Supabase) and on the computer that runs the work. A person on our side reads the result before it is delivered.",
      "Each of these services handles the text under its own terms. Please don’t send us documents you aren’t allowed to share with them.",
    ],
  },
  {
    title: "When we delete it",
    body: [
      `Your uploaded file, the result and every copy we hold are deleted ${RETENTION_DAYS} days after you place the order. Download your result before then.`,
      "We keep the order record (date, word count, price, status, score and TrxID) for our accounts, but not the document.",
    ],
  },
  {
    title: "What we don’t do",
    body: [
      "We don’t sell your data, use your documents for marketing, or show them to anyone beyond the services and the review described above.",
    ],
  },
];

export const TERMS: Section[] = [
  {
    title: "The service",
    body: [
      `${SITE.name} rewrites business writing, such as reports, proposals, letters and emails, so it reads naturally, and checks that every number, name and term survives. We aim for a human score of 90% or more on StealthWriter’s AI check, but no one can promise how a detector will judge a text, and we don’t guarantee any score.`,
    ],
  },
  {
    title: "Business use only",
    body: [
      "The service is for business and professional writing. You may not use it for coursework, assignments, theses, exam answers or any other graded academic work. We may cancel orders that break this rule.",
    ],
  },
  {
    title: "Your documents",
    body: [
      "You must own the document or have the right to have it rewritten, and it must not contain anything illegal. Read the result before you use it: you are responsible for the final document.",
    ],
  },
  {
    title: "Price and payment",
    body: [
      "The price is set per 1,000 words, counting every word in the document and rounding up to the next 1,000. You see it before you pay. Payment is by bKash, and work starts once we have confirmed your TrxID.",
    ],
  },
  {
    title: "Delivery and refunds",
    body: [
      "We deliver within 24 hours of confirming your payment, after a person on our side has checked the result. If we can’t produce a result we are willing to deliver, we refund all or part of the price to the bKash number you paid from.",
    ],
  },
  {
    title: "Deletion",
    body: [
      `Files are deleted ${RETENTION_DAYS} days after the order is placed. Download your result before then.`,
    ],
  },
  {
    title: "Changes",
    body: ["We may update these terms. The date below shows the current version."],
  },
];
