import Link from "next/link";
import { getUser } from "@/lib/auth";

/** The right end of the site header: into the app when signed in, otherwise sign in or start. */
export async function Account() {
  if (await getUser()) {
    return (
      <Link href="/orders" className="btn">
        My orders
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <Link href="/login" className="btn-quiet max-sm:hidden">
        Sign in
      </Link>
      <Link href="/new" className="btn">
        Start an order
      </Link>
    </div>
  );
}
