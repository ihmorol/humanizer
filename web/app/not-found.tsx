import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md space-y-6 pt-4 sm:pt-12">
      <div className="space-y-2">
        <h1 className="page-title">This page doesn’t exist</h1>
        <p className="leading-7 text-fg-2">
          The link may be wrong, or the order belongs to another account.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Link href="/orders" className="btn">
          My orders
        </Link>
        <Link href="/" className="text-sm text-fg-2 transition-colors duration-150 hover:text-fg">
          Home page
        </Link>
      </div>
    </div>
  );
}
