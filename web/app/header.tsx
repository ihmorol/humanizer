import Link from "next/link";
import { getUser, isAdmin } from "@/lib/auth";
import { signOut } from "./actions";

export async function Header() {
  const user = await getUser();
  if (!user) {
    return (
      <Link href="/login" className="text-sm font-medium">
        Sign in
      </Link>
    );
  }
  const admin = await isAdmin();
  return (
    <nav aria-label="Account" className="flex flex-wrap items-center gap-4 text-sm">
      <Link href="/new">New order</Link>
      <Link href="/orders">My orders</Link>
      {admin && <Link href="/admin">Admin</Link>}
      <form action={signOut}>
        <button type="submit" className="text-zinc-600 hover:text-zinc-900">
          Sign out
        </button>
      </form>
    </nav>
  );
}
