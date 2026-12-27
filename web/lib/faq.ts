import { MAX_FILE_MB } from "@/lib/files";
import { PAY_DAYS, RETENTION_DAYS } from "@/lib/orders";

export type FaqGroup = { title: string; items: { q: string; a: string }[] };

/** Every answer here must match the terms, the privacy policy and what the worker really does. */
export const FAQ: FaqGroup[] = [
  {
    title: "The result",
    items: [
      {
        q: "What stays exactly the same?",
        a: "Every number, unit, name and term. Headings and tables are never rewritten. If you send a DOCX, its headings, tables and styles come back in place.",
      },
      {
        q: "What if no rewrite of a paragraph is good enough?",
        a: "Then your own paragraph stays as you wrote it. We don’t swap a true sentence for a smoother one that is wrong.",
      },
      {
        q: "Do you promise a score on AI detectors?",
        a: "No. We aim for 90% human or more on the AI check we use, and we show you the score. No one can promise how another detector will judge a text.",
      },
      {
        q: "Should I read it before I send it?",
        a: "Yes. A person checks it on our side, but you know your business best and you are responsible for the final document.",
      },
      {
        q: "What if I find a mistake?",
        a: `Write to us with your order code and the sentence, within ${RETENTION_DAYS} days of placing the order. We compare it with your document, and we can put a corrected file on your order page.`,
      },
    ],
  },
  {
    title: "Ordering and paying",
    items: [
      {
        q: "What can I send?",
        a: `A DOCX or a PDF up to ${MAX_FILE_MB} MB, or pasted text, in English. A DOCX comes back as it was. A PDF comes back as a new Word file with its headings, lists and simple tables, but not its exact look. We can’t read a scanned PDF or one with a password.`,
      },
      {
        q: "What kind of writing do you take?",
        a: "Business writing: reports, proposals, letters and emails. We don’t take coursework, assignments, theses or any other graded academic work.",
      },
      {
        q: "Which words count for the price?",
        a: "All words of the document, rounded up to the next 1,000. Headings, short lines and tables count too, although they come back as you wrote them. When they are a good part of a Word file, your order page says so before you pay.",
      },
      {
        q: "How do I pay?",
        a: `By bKash Send Money. Your order page shows the number, the amount and your order code. You write the code as the reference, then enter the TrxID from your bKash message. You have ${PAY_DAYS} days for it.`,
      },
      {
        q: "How long does it take?",
        a: "We deliver within 24 hours of confirming your payment. Your order page shows each stage.",
      },
      {
        q: "What if you can’t do it?",
        a: "We refund all or part of the price to the bKash number you paid from.",
      },
    ],
  },
  {
    title: "Your document",
    items: [
      {
        q: "Who sees my document?",
        a: "Its text passes through a special model that writes the versions, an AI check that scores them, and frontier large language models that compare and combine them. Outside companies run these models, and our privacy policy names them. Then a person on our side reads the result.",
      },
      {
        q: "How long do you keep it?",
        a: `${RETENTION_DAYS} days from the day you order. Then your file, the result and every copy we hold are deleted. We keep only the order record, such as the date, word count and price. The companies that run the models follow their own rules for the text that passed through them.`,
      },
      {
        q: "Can I send something confidential?",
        a: "Only if you are allowed to share it with the companies named in our privacy policy. If you are not sure, ask in your company first.",
      },
    ],
  },
];
