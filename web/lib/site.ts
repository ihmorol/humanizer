export const SITE = {
  // Working name until the brand is chosen (docs/SPEC.md). Rename here.
  name: "Humanizer",
  tagline: "Business documents humanized, with every number, name and term intact.",
  contact: process.env.NEXT_PUBLIC_CONTACT_EMAIL ?? "",
};

/** The live address, for robots.txt and the sitemap. Vercel sets it, and it follows a custom domain. Server only. */
export const SITE_ORIGIN = process.env.VERCEL_PROJECT_PRODUCTION_URL
  ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
  : "http://localhost:3000";
