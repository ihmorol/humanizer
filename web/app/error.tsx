"use client";

export default function Error({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div className="card max-w-xl space-y-3">
      <h1 className="text-xl font-semibold">Something went wrong</h1>
      <p>Please try again. If it keeps happening, contact us.</p>
      <button type="button" className="btn" onClick={() => retry()}>
        Try again
      </button>
    </div>
  );
}
