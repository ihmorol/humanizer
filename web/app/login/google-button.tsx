"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { safeNext } from "@/lib/paths";
import { createClient } from "@/lib/supabase/browser";

export function GoogleButton() {
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function signIn() {
    setBusy(true);
    setFailed(false);
    const next = safeNext(params.get("next"));
    try {
      const { error } = await createClient().auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: `${location.origin}/auth/callback?next=${encodeURIComponent(next)}` },
      });
      if (!error) return; // the browser is on its way to Google
    } catch {
      // network failure: fall through to the message
    }
    setBusy(false);
    setFailed(true);
  }

  return (
    <div className="space-y-3">
      {(failed || params.get("error")) && (
        <p role="alert" className="error">
          {failed ? "We couldn’t reach Google. Check your connection and try again." : "Sign-in didn’t finish. Please try again."}
        </p>
      )}
      <button type="button" className="btn btn-lg w-full" onClick={signIn} disabled={busy}>
        {busy ? "Opening Google…" : "Continue with Google"}
      </button>
    </div>
  );
}
