export type NavItem = { href: string; label: string };

/** Links in the header of the public pages. */
export const SITE_NAV: NavItem[] = [
  { href: "/how-it-works", label: "How it works" },
  { href: "/pricing", label: "Pricing" },
  { href: "/trust", label: "Your document" },
  { href: "/faq", label: "Questions" },
];

/** Link columns in the footer of the public pages. */
export const FOOTER: { title: string; links: NavItem[] }[] = [
  {
    title: "Service",
    links: [
      { href: "/how-it-works", label: "How it works" },
      { href: "/pricing", label: "Pricing" },
      { href: "/new", label: "Start an order" },
      { href: "/orders", label: "My orders" },
    ],
  },
  {
    title: "Help",
    links: [
      { href: "/faq", label: "Questions" },
      { href: "/contact", label: "Contact" },
      { href: "/refunds", label: "Refunds" },
    ],
  },
  {
    title: "Trust",
    links: [
      { href: "/trust", label: "Your document" },
      { href: "/privacy", label: "Privacy" },
      { href: "/terms", label: "Terms" },
    ],
  },
];

/** Remembers that the sidebar's list is folded away. */
export const PANEL_COOKIE = "panel";
