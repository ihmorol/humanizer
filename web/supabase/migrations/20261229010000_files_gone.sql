-- Plan 8: an order whose files were deleted after 14 days while it was still open. Nothing can be
-- delivered any more, so only the refund is left. Safe on a database that already holds orders.

create or replace function public.deliver(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'delivered', delivered_at = now()
   where id = order_id and status = 'review' and output_path is not null and files_deleted_at is null;
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

create or replace function public.retry(order_id uuid) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  update public.orders set status = 'paid', fail_reason = null
   where id = order_id and files_deleted_at is null
     and (status = 'failed' or (status = 'processing' and pause_reason is not null));
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;

-- As before, and also a payment that nobody checked before the files were deleted: mark_paid()
-- refuses it, and to reject it would tell the customer that we never found it.
create or replace function public.refund(order_id uuid, amount int) returns void
language plpgsql security definer set search_path = ''
as $$
declare
  price int;
begin
  perform public.require_admin();
  select price_bdt into price from public.orders
   where id = order_id and (status in ('paid', 'review', 'failed', 'delivered')
     or (status = 'processing' and pause_reason is not null)
     or (status = 'awaiting_payment' and trx_id is not null and files_deleted_at is not null)) for update;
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

-- The operator hears of files that could not be deleted on time (G2.3).
alter table public.notices drop constraint notices_kind_check;
alter table public.notices add constraint notices_kind_check
  check (kind in (
    'payment_to_check', 'ready_for_review', 'order_failed',                               -- to the operator
    'stealthwriter_stopped', 'order_stuck', 'engines_paused', 'no_engine', 'budget_spent', -- to the operator, from the worker
    'files_not_deleted',
    'payment_confirmed', 'payment_rejected', 'delivered', 'corrected', 'refunded'));      -- to the customer
