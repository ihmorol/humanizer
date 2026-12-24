import Link from "next/link";

/** The words of the 404 page, inside whichever frame it opens in. */
export function Missing() {
  return (
    <div className="max-w-md space-y-6">
      <div className="space-y-2">
        <h1 className="text-[28px] leading-tight tracking-[-0.03em]">This page doesn’t exist</h1>
        <p className="text-fg-2">The link may be wrong, or the order belongs to another account.</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <Link href="/orders" className="btn">
          My orders
        </Link>
        <Link href="/" className="btn-quiet">
          Home page
        </Link>
      </div>
    </div>
  );
}
