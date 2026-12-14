import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { GoogleButton } from "./google-button";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="card mx-auto max-w-sm space-y-4">
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="text-sm text-zinc-600">Use your Google account. We only receive your name and email address.</p>
      <Suspense fallback={<button className="btn w-full" disabled>Continue with Google</button>}>
        <GoogleButton />
      </Suspense>
      <p className="text-xs text-zinc-500">
        By continuing you agree to the{" "}
        <Link href="/terms" className="underline">
          terms
        </Link>{" "}
        and the{" "}
        <Link href="/privacy" className="underline">
          privacy policy
        </Link>
        .
      </p>
    </div>
  );
}
