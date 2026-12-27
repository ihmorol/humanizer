import { PAY_DAYS, RETENTION_DAYS } from "@/lib/orders";
import { SITE } from "@/lib/site";

export type Section = { title: string; body: string[] };

export const PRIVACY_UPDATED = "27 December 2026";
export const TERMS_UPDATED = "27 December 2026";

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
      "Your name and email address. You sign in with your Google account, and Google gives them to us. We never see your Google password.",
      "The documents you upload or paste, and the humanized result.",
      "Order details: word count, price, status, human score, and the bKash transaction ID (TrxID) you give us. We never see your bKash PIN or balance.",
    ],
  },
  {
    title: "Where your documents go",
    body: [
      "To do the work, the text of your document passes through two outside services. StealthWriter writes several rewritten versions of each part of your text and scores how human it reads. Anthropic’s Claude, an AI model, combines the best of those versions and checks every number, name and term against your original.",
      "The site runs on Vercel. When you order, it opens your file there for a moment to count the words, and keeps no copy there. Your files are kept in private cloud storage (Supabase) and on the computer that runs the work. A person on our side reads the result before it is delivered.",
      "We email you about your order: when the payment is confirmed or not found, when the result is ready or corrected, and when we refund you. These emails go through Gmail (Google). They hold your order code and a link, and they never hold your document or its name.",
      "Each of these services handles the text under its own terms. Please don’t send us documents you aren’t allowed to share with them.",
    ],
  },
  {
    title: "When we delete it",
    body: [
      `Your uploaded file, the result and every copy we hold are deleted ${RETENTION_DAYS} days after you place the order, and so is the file’s name. Download your result before then.`,
      `A file that you upload without finishing the order is deleted within ${RETENTION_DAYS + 1} days.`,
      "We keep the order record (date, your email address, word count, price, status, score and TrxID) for our accounts, but not the document.",
      "You can ask us to delete the files earlier. Write to us with your order code.",
      "These dates are ours. StealthWriter and Anthropic follow their own rules. Anthropic says that it deletes the text within 30 days, or later when safety or the law asks for it. We can’t delete it there for you.",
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
      "The price is set per 1,000 words, counting every word in the document and rounding up to the next 1,000. Words in headings, short lines and tables count too, although they come back as you wrote them. You see the price before you pay. Payment is by bKash, and work starts once we have confirmed your TrxID.",
      `An order can be paid within ${PAY_DAYS} days. After that, please place a new one.`,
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
    body: ["We may update these terms. The date on this page shows the current version."],
  },
];

export const REFUNDS_UPDATED = "27 December 2026";

/** The refund page. It explains the refund rule in TERMS in steps, and promises nothing more than TERMS does. */
export const REFUNDS: Section[] = [
  {
    title: "When we refund",
    body: [
      "If we can’t produce a result we are willing to deliver, we refund all or part of the price.",
      "A person on our side decides this after checking the result. You don’t have to ask for it.",
    ],
  },
  {
    title: "How the money comes back",
    body: [
      "We send it by hand to the bKash number you paid from. Your order page then shows the order as refunded, with the amount.",
      "After a full refund there is no file to download. If we refund a part of the price after the delivery, you keep the file.",
    ],
  },
  {
    title: "If we can’t find your payment",
    body: [
      "Your order page tells you. Check the TrxID in your bKash message and enter it again. Nothing is lost: the order stays open while you do.",
    ],
  },
  {
    title: "If something in the result looks wrong",
    body: [
      `Write to us with your order code and the sentence. Please do it within ${RETENTION_DAYS} days of placing the order, because after that the files are deleted and we can’t compare them.`,
      "We compare the sentence with your document. We can put a corrected file on your order page, and you get an email when it is there.",
    ],
  },
  {
    title: "If you change your mind",
    body: [
      "You can leave an order unpaid and nothing happens. If you have already paid, write to us with your order code as soon as you can, because work starts once the payment is confirmed.",
    ],
  },
];
