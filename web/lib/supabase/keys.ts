/** The address and the public key of our Supabase project. Null until the owner has set them: the public
 * pages then work, and say that ordering opens soon. Next puts both into the build, so a change needs a
 * new deploy. */
export function publicKeys(): { url: string; key: string } | null {
  const url = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").trim().replace(/\/+$/, "");
  const key = (process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "").trim();
  return URL.canParse(url) && key ? { url, key } : null;
}

/** For code that only runs for a signed-in user, which nobody is without the keys. */
export function requireKeys(): { url: string; key: string } {
  const keys = publicKeys();
  if (!keys) throw new Error("The Supabase keys are not set. See docs/go-live.md.");
  return keys;
}
