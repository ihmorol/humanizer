import type { Metadata, Viewport } from "next";
import { Anek_Bangla, Figtree, IBM_Plex_Mono, Inter } from "next/font/google";
import { SITE } from "@/lib/site";
import "./globals.css";

// Inter in the app, Figtree on the public pages.
const app = Inter({ subsets: ["latin"], variable: "--font-inter" });
const site = Figtree({ subsets: ["latin"], variable: "--font-figtree" });
// Draws the ৳ sign, which the Latin fonts lack.
const bangla = Anek_Bangla({ subsets: ["bengali"], variable: "--font-anek-bangla", preload: false });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono", preload: false });

export const metadata: Metadata = {
  title: { default: SITE.name, template: `%s · ${SITE.name}` },
  description: SITE.tagline,
};

export const viewport: Viewport = { themeColor: "#f1f2f6", colorScheme: "light" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${app.variable} ${site.variable} ${bangla.variable} ${mono.variable}`}>
      <body>
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
