/** Facebook, Messenger and others open links in a window of their own. Google refuses its sign-in there
 * ("403: disallowed_useragent"), so the login page has to say how to get out. */
const APPS: [RegExp, string][] = [
  [/Orca-Android|MESSENGER|FBAN\/Messenger/, "Messenger"],
  [/FBAN|FBAV|FB_IAB/, "Facebook"],
  [/Instagram/, "Instagram"],
  [/LinkedInApp/, "LinkedIn"],
  [/Telegram/, "Telegram"],
  [/TikTok|musical_ly|BytedanceWebview/i, "TikTok"],
];

/** The app whose window shows this page, "this app" when we don't know its name, or null in a browser. */
export function inAppName(userAgent: string): string | null {
  const known = APPS.find(([mark]) => mark.test(userAgent));
  if (known) return known[1];
  const android = /; wv\)/.test(userAgent); // Android marks every such window
  const iphone = /iPhone|iPad|iPod/.test(userAgent) && /AppleWebKit/.test(userAgent) && !/Safari\//.test(userAgent);
  return android || iphone ? "this app" : null;
}
