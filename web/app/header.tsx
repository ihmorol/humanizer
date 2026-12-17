import Link from "next/link";
import { getUser, isAdmin } from "@/lib/auth";
import { signOut } from "./actions";
import { NavLink } from "./client-ui";

export async function Header() {
  const user = await getUser();
  if (!user) {
    return (
      <Link href="/login" className="text-sm text-fg-2 transition-colors duration-150 hover:text-fg">
        Sign in
      </Link>
    );
  }
  const admin = await isAdmin();
  return (
    <nav aria-label="Account" className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
      <NavLink href="/new">New order</NavLink>
      <NavLink href="/orders">My orders</NavLink>
      {admin && <NavLink href="/admin">Admin</NavLink>}
      <form action={signOut}>
        <button type="submit" className="text-fg-3 transition-colors duration-150 hover:text-fg">
          Sign out
        </button>
      </form>
    </nav>
  );
}
