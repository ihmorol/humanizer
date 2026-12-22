import Link from "next/link";
import { getUser, isAdmin } from "@/lib/auth";
import { signOut } from "./actions";
import { NavLink } from "./client-ui";

export async function Header() {
  const user = await getUser();
  if (!user) {
    return (
      <nav aria-label="Main" className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[15px] font-medium text-fg-2">
        <Link href="/#process" className="hidden transition-colors duration-150 hover:text-fg sm:block">
          How it works
        </Link>
        <Link href="/#pricing" className="hidden transition-colors duration-150 hover:text-fg sm:block">
          Pricing
        </Link>
        <Link href="/login" className="transition-colors duration-150 hover:text-fg">
          Sign in
        </Link>
      </nav>
    );
  }
  const admin = await isAdmin();
  return (
    <nav aria-label="Account" className="-mx-3 flex flex-wrap items-center gap-x-1 gap-y-2 text-[15px]">
      <NavLink href="/new">New order</NavLink>
      <NavLink href="/orders">My orders</NavLink>
      {admin && <NavLink href="/admin">Admin</NavLink>}
      <form action={signOut}>
        <button type="submit" className="px-3 py-1.5 text-fg-3 transition-colors duration-150 hover:text-fg">
          Sign out
        </button>
      </form>
    </nav>
  );
}
