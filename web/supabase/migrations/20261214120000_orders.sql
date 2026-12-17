-- Plan 2: orders, settings and admins for the web app.
--
-- Who writes what:
--   browsers   read only, through RLS (own orders; admins every order)
--   functions  submit_trx (customer); mark_paid, reject_payment, deliver, refund, retry (admin)
--   server     inserts orders with the secret key, after computing the price
--   worker     (Plan 3, secret key) paid -> processing -> review (score, report, output_path)
--              or failed (fail_reason); sets files_deleted_at 14 days after created_at
--
-- Order states:
--   awaiting_payment -> paid -> processing -> review -> delivered
--   processing -> failed -> paid (retry)
--   paid | review | failed -> refunded (full price) | partially_refunded (less)

create table public.admins (
  email text primary key check (email = lower(email))
);
alter table public.admins enable row level security;
-- No policies: only the secret key and the security-definer functions below read it.

create function public.is_admin() returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (select 1 from public.admins where email = lower(auth.jwt() ->> 'email'))
$$;

create function public.require_admin() returns void
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not public.is_admin() then
    raise exception 'not_allowed';
  end if;
end
$$;

create table public.settings (
  key text primary key check (key in ('price_per_1000_bdt', 'max_words', 'bkash_number')),
  value jsonb not null
);
alter table public.settings enable row level security;
create policy "everyone reads settings" on public.settings
  for select using (true);
create policy "admins change settings" on public.settings
  for update to authenticated using (public.is_admin()) with check (public.is_admin());

-- Ordering stays closed until an admin sets a price and a bKash number.
insert into public.settings (key, value) values
  ('price_per_1000_bdt', '0'),
  ('max_words', '5000'),
  ('bkash_number', '""');

create table public.orders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id),
  email text not null,
  status text not null default 'awaiting_payment' check (status in (
    'awaiting_payment', 'paid', 'processing', 'review', 'delivered', 'failed', 'refunded', 'partially_refunded')),
  kind text not null check (kind in ('docx', 'pdf', 'text')),
  filename text not null,
  words int not null check (words > 0),
  price_bdt int not null check (price_bdt > 0),
  input_path text not null,
  output_path text,
  trx_id text unique,
  trx_rejected_at timestamptz,
  score numeric,
  report jsonb,
  fail_reason text,
  refund_bdt int check (refund_bdt > 0),
  created_at timestamptz not null default now(),
  paid_at timestamptz,
  delivered_at timestamptz,
  files_deleted_at timestamptz
);
create index orders_user_created on public.orders (user_id, created_at desc);
alter table public.orders enable row level security;
create policy "customers read their orders, admins read all" on public.orders
  for select to authenticated using (user_id = auth.uid() or public.is_admin());

-- Grant exactly what browsers need; never rely on the project's default privileges.
revoke all on public.orders, public.admins, public.settings from anon, authenticated;
grant select on public.orders to authenticated;
grant select on public.settings to anon, authenticated;
grant update (value) on public.settings to authenticated;

-- The server and the worker use the secret key (service_role): grant what they use instead of relying on defaults.
grant select, insert, update on public.orders to service_role;
grant select on public.settings, public.admins to service_role;
grant execute on function public.is_admin() to authenticated;

create function public.submit_trx(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  t text := upper(btrim(trx));
begin
  if t is null or t !~ '^[A-Z0-9]{8,12}$' then
    raise exception 'invalid_trx';
  end if;
  update public.orders set trx_id = t, trx_rejected_at = null
   where id = order_id and user_id = auth.uid() and status = 'awaiting_payment' and files_deleted_at is null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.mark_paid(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', paid_at = now()
   where id = order_id and status = 'awaiting_payment' and trx_id = trx and files_deleted_at is null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.reject_payment(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set trx_id = null, trx_rejected_at = now()
   where id = order_id and status = 'awaiting_payment' and trx_id = trx;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.deliver(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'delivered', delivered_at = now()
   where id = order_id and status = 'review' and output_path is not null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create function public.refund(order_id uuid, amount int) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  price int;
begin
  perform public.require_admin();
  select price_bdt into price from public.orders
   where id = order_id and status in ('paid', 'review', 'failed') for update;
  if not found then
    raise exception 'not_allowed';
  end if;
  if amount is null or amount < 1 or amount > price then
    raise exception 'bad_amount';
  end if;
  update public.orders
     set status = case when amount = price then 'refunded' else 'partially_refunded' end,
         refund_bdt = amount
   where id = order_id;
end
$$;

create function public.retry(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', fail_reason = null
   where id = order_id and status = 'failed';
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

revoke execute on function
  public.require_admin(), public.submit_trx(uuid, text), public.mark_paid(uuid, text), public.reject_payment(uuid, text),
  public.deliver(uuid), public.refund(uuid, int), public.retry(uuid)
  from public, anon;
grant execute on function
  public.submit_trx(uuid, text), public.mark_paid(uuid, text), public.reject_payment(uuid, text),
  public.deliver(uuid), public.refund(uuid, int), public.retry(uuid)
  to authenticated;

-- No storage policies: browsers upload only through signed upload URLs the server makes
-- and download only through 60-second signed URLs, so nobody needs direct file access.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values
  ('inputs', 'inputs', false, 10485760, array[
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/pdf', 'text/plain']),
  ('outputs', 'outputs', false, null, null);
