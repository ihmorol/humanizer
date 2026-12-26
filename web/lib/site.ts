export const SITE = {
  // Working name until the brand is chosen (docs/SPEC.md). Rename here.
  name: "Humanizer",
  tagline: "Business documents humanized, with every number, name and term intact.",
  contact: process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "",
};

/** A link that opens an email to us, or null while there is no address yet. The subject names the order, so
 * nobody has to copy the code. */
export function mailLink(address: string, subject?: string): string | null {
  if (!address) return null;
  return `mailto:${address}${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`;
}

/** The live address, for robots.txt and the sitemap. Vercel sets it, and it follows a custom domain. Server only. */
export const SITE_ORIGIN = process.env.VERCEL_PROJECT_PRODUCTION_URL
  ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
  : "http://localhost:3000";
