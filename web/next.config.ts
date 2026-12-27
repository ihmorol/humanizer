import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Sent with every page: nobody can frame the site, guess a file's type, or see an order's address in a referrer.
  // Text that got into a page could not load a plugin, move its links or send its forms to another site.
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
      ],
    },
  ],
  // The development server prints what each server function gets, and orderText() gets the customer's text (G2.2).
  logging: { serverFunctions: false },
  // The development badge covers the account button in its default corner.
  devIndicators: { position: "bottom-right" },
  turbopack: {
    // This folder, also when a folder above it holds another project.
    root: import.meta.dirname,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
