import { NextResponse, type NextRequest } from "next/server";
import { safeNext } from "@/lib/paths";
import { publicKeys } from "@/lib/supabase/keys";
import { createClient } from "@/lib/supabase/server";

/** Google sends the user back here with a one-time code; trade it for a session cookie. */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const code = searchParams.get("code");
  if (code && publicKeys()) {
    const supabase = await createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(new URL(safeNext(searchParams.get("next")), origin));
  }
  return NextResponse.redirect(new URL("/login?error=1", origin));
}
