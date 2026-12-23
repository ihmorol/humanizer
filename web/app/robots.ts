import type { MetadataRoute } from "next";
import { SITE_ORIGIN } from "@/lib/site";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/new", "/orders", "/admin", "/auth", "/login"] },
    sitemap: `${SITE_ORIGIN}/sitemap.xml`,
  };
}
