import type { MetadataRoute } from "next";
import { SITE_ORIGIN } from "@/lib/site";

const PAGES = ["/", "/how-it-works", "/pricing", "/trust", "/faq", "/contact", "/refunds", "/privacy", "/terms"];

export default function sitemap(): MetadataRoute.Sitemap {
  return PAGES.map((path) => ({ url: `${SITE_ORIGIN}${path}` }));
}
