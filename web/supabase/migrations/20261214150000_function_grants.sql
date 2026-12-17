-- Supabase grants EXECUTE on new functions to anon and authenticated by default.
-- is_admin is for the RLS policies of signed-in users; require_admin runs only
-- inside the admin functions, as their owner.
revoke execute on function public.is_admin() from public, anon;
revoke execute on function public.require_admin() from public, authenticated;
