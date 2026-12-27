"use client";

import { useSearchParams } from "next/navigation";
import { useState, useSyncExternalStore } from "react";
import { CopyButton } from "@/app/client-ui";
import { inAppName } from "@/lib/in-app";
import { safeNext } from "@/lib/paths";
import { createClient } from "@/lib/supabase/browser";

export function GoogleButton() {
  const params = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  // Null on the server and in the first render, so both agree.
  const app = useSyncExternalStore(() => () => {}, () => inAppName(navigator.userAgent), () => null);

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
      {app && (
        <div role="status" className="notice space-y-2">
          <p>
            Google doesn’t allow its sign-in inside {app === "this app" ? "another app" : app}. Open this page in Chrome
            or Safari: tap the menu (⋯ or ⋮) and choose “Open in browser”, or copy the address.
          </p>
          <p className="flex items-center justify-between gap-2">
            <span className="min-w-0 truncate font-medium">{location.host + location.pathname}</span>
            <CopyButton value={location.href} label="address" />
          </p>
        </div>
      )}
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
