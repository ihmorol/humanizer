"use client";

import Link from "next/link";

export default function Error({ retry }: { error: unknown; retry: () => void }) {
  return (
    <main id="main" className="mx-auto max-w-md space-y-6 px-5 py-20 sm:py-28">
      <div className="space-y-2">
        <h1 className="text-[28px] leading-tight tracking-[-0.03em]">Something went wrong</h1>
        <p className="text-fg-2">
          Please try again. If it keeps happening, contact us and tell us what you were doing.
        </p>
      </div>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn" onClick={() => retry()}>
          Try again
        </button>
        <Link href="/" className="btn-quiet">
          Home page
        </Link>
      </div>
    </main>
  );
}
