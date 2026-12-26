import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { UsedSentence } from "@/app/(site)/example";
import { Approved, Mark } from "@/app/ui";
import { getUser } from "@/lib/auth";
import { safeNext } from "@/lib/paths";
import { SITE } from "@/lib/site";
import { publicKeys } from "@/lib/supabase/keys";
import { GoogleButton } from "./google-button";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <div className="site grid min-h-dvh lg:grid-cols-2">
      <Suspense fallback={null}>
        <SignedInRedirect searchParams={searchParams} />
      </Suspense>
      <main id="main" className="flex flex-col px-5 py-6 sm:px-10">
        <Link href="/" className="flex w-fit items-center gap-2.5 text-[17px] font-semibold tracking-[-0.02em]">
          <Mark size={30} />
          {SITE.name}
        </Link>
        <div className="m-auto w-full max-w-sm space-y-7 py-16">
          <div className="space-y-3">
            <h1 className="text-[36px] leading-[1.1] tracking-[-0.035em]">Sign in to order</h1>
            <p className="text-[17px] leading-7 text-fg-2">
              Use your Google account. We only receive your name and email address.
            </p>
          </div>
          {publicKeys() ? (
            <Suspense
              fallback={
                <button type="button" className="btn btn-lg w-full" disabled>
                  Continue with Google
                </button>
              }
            >
              <GoogleButton />
            </Suspense>
          ) : (
            <p className="notice">Ordering opens soon, and you can sign in then. Please check back later.</p>
          )}
          <p className="text-sm text-fg-3">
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
      </main>
      <aside aria-label="Example result" className="relative hidden items-center overflow-hidden border-l border-line bg-tint justify-center p-14 lg:flex">
        <div aria-hidden="true" className="glow absolute inset-0" />
        <div className="card relative w-full max-w-md p-9">
          <p className="text-sm text-fg-3">Example document</p>
          <p className="mt-6 text-xl font-semibold tracking-[-0.02em]">3. Dispatch performance</p>
          <p className="mt-3 text-lg leading-10">
            <UsedSentence />
          </p>
          <p className="mt-8 flex items-center gap-2.5 border-t border-line pt-5 text-[15px] font-medium">
            <Approved size={22} />
            Approved by a person
          </p>
        </div>
      </aside>
    </div>
  );
}

/** Someone already signed in goes straight on to where they were headed. */
async function SignedInRedirect({ searchParams }: Pick<PageProps<"/login">, "searchParams">) {
  const { next } = await searchParams;
  if (await getUser()) redirect(safeNext(typeof next === "string" ? next : null));
  return null;
}
