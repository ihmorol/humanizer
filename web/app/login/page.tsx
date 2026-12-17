import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getUser } from "@/lib/auth";
import { safeNext } from "@/lib/paths";
import { GoogleButton } from "./google-button";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-12">
      <Suspense fallback={null}>
        <SignedInRedirect searchParams={searchParams} />
      </Suspense>
      <div className="card space-y-6 p-8">
        <div className="space-y-2">
          <h1 className="text-2xl tracking-[-0.01em]">Sign in</h1>
          <p className="text-sm text-fg-2">Use your Google account. We only receive your name and email address.</p>
        </div>
        <Suspense
          fallback={
            <button type="button" className="btn w-full" disabled>
              Continue with Google
            </button>
          }
        >
          <GoogleButton />
        </Suspense>
        <p className="text-xs leading-5 text-fg-3">
          By continuing you agree to the{" "}
          <Link href="/terms" className="link">
            terms
          </Link>{" "}
          and the{" "}
          <Link href="/privacy" className="link">
            privacy policy
          </Link>
          .
        </p>
      </div>
    </div>
  );
}

/** Someone already signed in goes straight on to where they were headed. */
async function SignedInRedirect({ searchParams }: Pick<PageProps<"/login">, "searchParams">) {
  const { next } = await searchParams;
  if (await getUser()) redirect(safeNext(typeof next === "string" ? next : null));
  return null;
}
