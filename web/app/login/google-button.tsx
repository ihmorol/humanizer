"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { safeNext } from "@/lib/paths";
import { createClient } from "@/lib/supabase/browser";

export function GoogleButton() {
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setBusy(true);
    const next = safeNext(params.get("next"));
    const { error } = await createClient().auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${location.origin}/auth/callback?next=${encodeURIComponent(next)}` },
    });
    if (error) setBusy(false);
  }

  return (
    <>
      {params.get("error") && (
        <p role="alert" className="error">
          Sign-in didn’t finish. Please try again.
        </p>
      )}
      <button type="button" className="btn w-full" onClick={signIn} disabled={busy}>
        Continue with Google
      </button>
    </>
  );
}
