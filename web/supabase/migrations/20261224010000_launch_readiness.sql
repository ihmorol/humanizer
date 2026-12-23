-- Plan 5: a pause switch, a limit on waiting work, an atomic upload cap, notices for the
-- emails, the reason an order is paused, early deletion, and the worker's last run.

-- 1. Two more settings. A missing max_queue_words keeps ordering closed.
alter table public.settings drop constraint settings_key_check;
alter table public.settings add constraint settings_key_check
  check (key in ('price_per_1000_bdt', 'max_words', 'bkash_number', 'orders_paused', 'max_queue_words'));
insert into public.settings (key, value) values ('orders_paused', 'false'), ('max_queue_words', '5000');

-- 2. Order columns.
--   pause_reason         why a processing order waits (a login, a limit, a spent budget).
--                        The worker writes it. Operator only, like fail_reason.
--   delete_requested_at  the customer asked for an early deletion. The worker deletes the
--                        files on its next pass, then sets files_deleted_at.
alter table public.orders
  add column pause_reason text,
  add column delete_requested_at timestamptz;
grant select (delete_requested_at) on public.orders to authenticated;

-- 3. The work waiting for the worker, in words: paid and running orders, and unpaid ones
--    whose customer says they have paid. An order somebody only looked at does not count.
create function public.queue_words() returns int
language sql stable security definer set search_path = ''
as $$
  select coalesce(sum(words), 0)::int from public.orders
   where status in ('paid', 'processing')
      or (status = 'awaiting_payment' and trx_id is not null and files_deleted_at is null)
$$;

-- 4. The daily upload cap, counted when a link is given out. The lock makes two requests
--    at once count one after the other.
create table public.upload_claims (
  user_id uuid not null references auth.users (id) on delete cascade,
  at timestamptz not null default now()
);
create index upload_claims_user_at on public.upload_claims (user_id, at);
alter table public.upload_claims enable row level security;

create function public.claim_upload(uid uuid, cap int) returns boolean
language plpgsql security definer set search_path = ''
as $$
begin
  perform pg_advisory_xact_lock(hashtextextended(uid::text, 0));
  delete from public.upload_claims where user_id = uid and at < now() - interval '1 day';
  if (select count(*) from public.upload_claims where user_id = uid) >= cap then
    return false;
  end if;
  insert into public.upload_claims (user_id) values (uid);
  return true;
end
$$;

-- 5. Notices: what the operator or the customer should hear about. worker/mail.py sends
--    each one as an email and closes it. detail is the worker's own reason for a stop. It
--    never holds a fail_reason: that one can name words of the customer's document (G2.2).
create table public.notices (
  id bigint generated always as identity primary key,
  kind text not null check (kind in (
    'payment_to_check', 'ready_for_review', 'order_failed',                          -- to the operator
    'stealthwriter_stopped', 'engines_paused', 'no_engine', 'budget_spent',          -- to the operator, from the worker
    'payment_confirmed', 'payment_rejected', 'delivered', 'refunded')),              -- to the customer
  order_id uuid references public.orders (id) on delete cascade,
  detail text,
  created_at timestamptz not null default now(),
  closed_at timestamptz,
  result text,
  tries int not null default 0
);
create index notices_open on public.notices (id) where closed_at is null;
alter table public.notices enable row level security;

create function public.order_changed() returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  k text;
begin
  if new.status <> 'processing' then
    new.pause_reason := null;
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
  end if;
  -- A customer can change the TrxID as often as they like: one notice an hour, but always a
  -- new one after a rejection.
  if k = 'payment_to_check' and exists (
    select 1 from public.notices n where n.order_id = new.id and n.kind = k
       and n.created_at > greatest(now() - interval '1 hour', coalesce(old.trx_rejected_at, '-infinity'))) then
    k := null;
  end if;
  if k is not null then
    insert into public.notices (kind, order_id) values (k, new.id);
  end if;
  return new;
end
$$;
create trigger order_changed before update on public.orders
  for each row execute function public.order_changed();

-- 6. The operator decides about a paused order too: back to the queue, or the money back.
create or replace function public.retry(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', fail_reason = null
   where id = order_id and (status = 'failed' or (status = 'processing' and pause_reason is not null));
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create or replace function public.refund(order_id uuid, amount int) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  price int;
begin
  perform public.require_admin();
  select price_bdt into price from public.orders
   where id = order_id and (status in ('paid', 'review', 'failed')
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

-- 7. Early deletion, when a customer asks for it. An order that is paid for and still open
--    is refunded or delivered first, and a TrxID is checked first.
create function public.request_deletion(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set delete_requested_at = now()
   where id = order_id and files_deleted_at is null and delete_requested_at is null
     and ((status = 'awaiting_payment' and trx_id is null)
       or status in ('delivered', 'refunded', 'partially_refunded'));
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create or replace function public.submit_trx(order_id uuid, trx text) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  t text := upper(btrim(trx));
begin
  if t is null or t !~ '^[A-Z0-9]{8,12}$' then
    raise exception 'invalid_trx';
  end if;
  update public.orders set trx_id = t, trx_rejected_at = null
   where id = order_id and user_id = auth.uid() and status = 'awaiting_payment'
     and files_deleted_at is null and delete_requested_at is null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

-- 8. When the worker last ran, so the operator sees a worker that stopped.
create table public.worker_seen (
  id boolean primary key default true check (id),
  seen_at timestamptz
);
insert into public.worker_seen (id) values (true);
alter table public.worker_seen enable row level security;

create function public.admin_worker_seen() returns timestamptz
language sql stable security definer set search_path = ''
as $$
  select seen_at from public.worker_seen where public.is_admin()
$$;

-- 9. Grants: exactly what each side uses.
revoke all on public.upload_claims, public.notices, public.worker_seen from anon, authenticated;
grant select, insert, update on public.notices to service_role;
grant select, update on public.worker_seen to service_role;
revoke execute on function public.queue_words(), public.claim_upload(uuid, int), public.order_changed()
  from public, anon, authenticated;
grant execute on function public.queue_words(), public.claim_upload(uuid, int) to service_role;
revoke execute on function public.request_deletion(uuid), public.admin_worker_seen() from public, anon;
grant execute on function public.request_deletion(uuid), public.admin_worker_seen() to authenticated;
