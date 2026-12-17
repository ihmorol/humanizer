"use client";

import Link from "next/link";

export default function Error({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div className="mx-auto max-w-md space-y-6 pt-4 sm:pt-12">
      <div className="space-y-2">
        <h1 className="page-title">Something went wrong</h1>
        <p className="leading-7 text-fg-2">
          Please try again. If it keeps happening, contact us and tell us what you were doing.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <button type="button" className="btn" onClick={() => retry()}>
          Try again
        </button>
        <Link href="/" className="text-sm text-fg-2 transition-colors duration-150 hover:text-fg">
          Back to the home page
        </Link>
      </div>
    </div>
  );
}
