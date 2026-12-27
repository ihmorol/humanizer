import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { SITE, SITE_ORIGIN } from "@/lib/site";
import "./globals.css";

// The fonts are in the repo, so a build needs no other site. Licence: app/fonts/OFL.txt.
const sans = localFont({ src: "./fonts/inter-latin.woff2", weight: "100 900", variable: "--font-inter" });
// Draws the ৳ sign and Bangla file names, which Inter lacks. The browser loads it only for these letters.
const bangla = localFont({
  src: "./fonts/anek-bangla-bengali.woff2",
  weight: "100 800",
  variable: "--font-anek-bangla",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+0964-0965, U+0980-09FE, U+200C-200D, U+20B9, U+25CC" }],
});
const mono = localFont({
  src: [
    { path: "./fonts/plex-mono-latin-400.woff2", weight: "400" },
    { path: "./fonts/plex-mono-latin-500.woff2", weight: "500" },
  ],
  variable: "--font-plex-mono",
  preload: false,
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_ORIGIN),
  title: { default: SITE.name, template: `%s · ${SITE.name}` },
  description: SITE.tagline,
  // What Messenger, WhatsApp and others show under a shared link. Each page's own title and description go in.
  openGraph: { type: "website", siteName: SITE.name },
  twitter: { card: "summary_large_image" },
};

export const viewport: Viewport = { themeColor: "#1a1a1a", colorScheme: "light dark" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${bangla.variable} ${mono.variable}`}>
      <body>
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
