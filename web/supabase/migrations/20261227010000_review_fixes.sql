-- Plan 6: the fixes from the review. Safe on a database that already holds orders.

-- 1. Admin rights need an account that was made with Google. With another sign-in method
--    switched on, somebody else could make an account with the owner's address.
create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce(auth.jwt() -> 'app_metadata' ->> 'provider', '') = 'google'
     and exists (select 1 from public.admins where email = lower(auth.jwt() ->> 'email'))
$$;

-- The same rule as before, but asked once per query, not once per row.
alter policy "customers read their orders, admins read all" on public.orders
  using (user_id = (select auth.uid()) or (select public.is_admin()));
create index orders_status_created on public.orders (status, created_at);

-- 2. Order columns.
--   trx_rejections  how many TrxIDs of this order the operator rejected. Operator only.
--   corrected_at    the operator put a corrected file in place of the result.
--   words_kept      of the words, those in tables, headings and short lines: they come back
--                   unchanged, and the customer reads that before paying.
alter table public.orders
  add column trx_rejections int not null default 0,
  add column corrected_at timestamptz,
  add column words_kept int not null default 0 check (words_kept >= 0);
grant select (corrected_at, words_kept) on public.orders to authenticated;

-- 3. Notices: StealthWriter gives no result for one order while the others go on, and a
--    corrected result after the delivery.
alter table public.notices drop constraint notices_kind_check;
alter table public.notices add constraint notices_kind_check
  check (kind in (
    'payment_to_check', 'ready_for_review', 'order_failed',                               -- to the operator
    'stealthwriter_stopped', 'order_stuck', 'engines_paused', 'no_engine', 'budget_spent', -- to the operator, from the worker
    'payment_confirmed', 'payment_rejected', 'delivered', 'corrected', 'refunded'));      -- to the customer

create or replace function public.order_changed() returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  k text;
begin
  if new.status <> 'processing' then
    new.pause_reason := null;
  end if;
  -- Once the files are deleted, nothing that names or quotes the document stays (G2.3).
  if new.files_deleted_at is not null then
    new.filename := 'Deleted document';
    new.report := null;
    if old.files_deleted_at is null then
      new.fail_reason := null;
    end if;
  end if;
  if new.status = 'awaiting_payment' and new.trx_id is distinct from old.trx_id then
    k := case when new.trx_id is null then 'payment_rejected' else 'payment_to_check' end;
  elsif new.status is distinct from old.status then
    k := case new.status
      when 'paid' then case when old.status = 'awaiting_payment' then 'payment_confirmed' end -- not a retry
      when 'review' then 'ready_for_review'
      when 'failed' then 'order_failed'
      when 'delivered' then 'delivered'
      when 'refunded' then 'refunded'
      when 'partially_refunded' then 'refunded'
    end;
  elsif new.corrected_at is distinct from old.corrected_at and new.delivered_at is not null then
    k := 'corrected';
  end if;
  -- A customer can change the TrxID as often as they like: one notice an hour, but always a
  -- new one after a rejection.
  if k = 'payment_to_check' and exists (
    select 1 from public.notices n where n.order_id = new.id and n.kind = k
       and n.created_at > greatest(now() - interval '1 hour', coalesce(old.trx_rejected_at, '-infinity'))) then
    k := null;
  end if;
  -- Two corrections in a row are one email.
  if k = 'corrected' and exists (
    select 1 from public.notices n where n.order_id = new.id and n.kind = k and n.closed_at is null) then
    k := null;
  end if;
  if k is not null then
    insert into public.notices (kind, order_id) values (k, new.id);
  end if;
  return new;
end
$$;

-- 4. Made-up payments. A rejected TrxID costs the operator time, and before the check it holds
--    a place in the queue. So after one rejection the unpaid orders of that customer hold no
--    place, and after five they have to write to us. Both count the last 30 days.
create function public.rejected_trx(uid uuid) returns int
language sql stable security definer set search_path = ''
as $$
  select coalesce(sum(trx_rejections), 0)::int from public.orders
   where user_id = uid and created_at > now() - interval '30 days'
$$;

create or replace function public.queue_words() returns int
language sql stable security definer set search_path = ''
as $$
  select coalesce(sum(words), 0)::int from public.orders
   where status in ('paid', 'processing')
      or (status = 'awaiting_payment' and trx_id is not null and files_deleted_at is null
          and public.rejected_trx(user_id) = 0)
$$;

-- The first payment comes within 10 days of the order: the work and the download must fit in
-- the 14 days before the files are deleted. PAY_DAYS in web/lib/orders.ts says the same.
create or replace function public.submit_trx(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  t text := upper(btrim(trx));
  o public.orders;
begin
  if t is null or t !~ '^[A-Z0-9]{8,12}$' then
    raise exception 'invalid_trx';
  end if;
  select * into o from public.orders
   where id = order_id and user_id = auth.uid() and status = 'awaiting_payment'
     and files_deleted_at is null and delete_requested_at is null for update;
  if not found then
    raise exception 'not_allowed';
  end if;
  if o.trx_id is null and o.trx_rejected_at is null and o.created_at < now() - interval '10 days' then
    raise exception 'too_late';
  end if;
  if public.rejected_trx(o.user_id) >= 5 then
    raise exception 'too_many_trx';
  end if;
  update public.orders set trx_id = t, trx_rejected_at = null where id = o.id;
end
$$;

create or replace function public.reject_payment(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set trx_id = null, trx_rejected_at = now(), trx_rejections = trx_rejections + 1
   where id = order_id and status = 'awaiting_payment' and trx_id = trx;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

-- The operator found the payment, but the customer never entered the TrxID on the site.
create function public.enter_payment(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  t text := upper(btrim(trx));
begin
  perform public.require_admin();
  if t is null or t !~ '^[A-Z0-9]{8,12}$' then
    raise exception 'invalid_trx';
  end if;
  update public.orders set trx_id = t, trx_rejected_at = null, status = 'paid', paid_at = now()
   where id = order_id and status = 'awaiting_payment' and trx_id is null
     and files_deleted_at is null and delete_requested_at is null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

-- 5. A delivered order can be refunded and corrected: customers report wrong sentences after
--    they have read the result. delivered_at stays, so a part refund leaves them the file.
create or replace function public.refund(order_id uuid, amount int) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  price int;
begin
  perform public.require_admin();
  select price_bdt into price from public.orders
   where id = order_id and (status in ('paid', 'review', 'failed', 'delivered')
     or (status = 'processing' and pause_reason is not null)) for update;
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

create function public.mark_corrected(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set corrected_at = clock_timestamp()
   where id = order_id and output_path is not null and files_deleted_at is null and delete_requested_at is null
     and (status = 'review' or (status in ('delivered', 'partially_refunded') and delivered_at is not null));
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

-- 6. Any order, closed ones too: by the start of its code, a part of the email, or the TrxID.
--    Without words: the newest orders.
create function public.find_orders(q text) returns setof public.orders
language sql stable security definer set search_path = ''
as $$
  select o.* from public.orders o, (select lower(btrim(coalesce(q, ''))) as w) s
   where public.is_admin()
     and (starts_with(o.id::text, s.w) or position(s.w in lower(o.email)) > 0 or lower(o.trx_id) = s.w)
   order by o.created_at desc
   limit 50
$$;

-- 7. Old orders: what the new rules would have done. No notice comes from these.
update public.orders set trx_rejections = 1 where trx_rejected_at is not null and status = 'awaiting_payment';
update public.orders set filename = 'Deleted document', report = null, fail_reason = null where files_deleted_at is not null;

-- 8. Grants: exactly what each side uses.
revoke execute on function public.rejected_trx(uuid) from public, anon, authenticated;
revoke execute on function public.enter_payment(uuid, text), public.mark_corrected(uuid), public.find_orders(text)
  from public, anon;
grant execute on function public.enter_payment(uuid, text), public.mark_corrected(uuid), public.find_orders(text)
  to authenticated;
