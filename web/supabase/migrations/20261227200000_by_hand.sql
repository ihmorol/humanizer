-- Plan 7: version 1 works by hand. The operator humanizes a paid document outside the system and
-- uploads the finished file. Safe on a database that already holds orders.

-- 1. Which version runs. false: by hand, and the worker takes no order. true: version 2, the worker
--    does the work with StealthWriter and an AI engine. python3 -m worker.golive writes it.
alter table public.settings drop constraint settings_key_check;
alter table public.settings add constraint settings_key_check
  check (key in ('price_per_1000_bdt', 'max_words', 'bkash_number', 'orders_paused', 'max_queue_words', 'automatic'));
insert into public.settings (key, value) values ('automatic', 'false');

-- 2. The finished document is in its place: the order waits for the operator's approval, as every
--    result does (G7.3). Also for an order that the worker failed or paused, so nothing of that
--    try stays. The path is the one that the worker uses: resultPath() in web/lib/orders.ts.
--    score: what the operator measured, or null.
create function public.hand_in(order_id uuid, score numeric) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  perform public.require_admin();
  if hand_in.score < 0 or hand_in.score > 100 then -- NaN is larger than every number
    raise exception 'bad_score';
  end if;
  update public.orders o
     set status = 'review', output_path = o.user_id || '/' || o.id || '.docx', score = hand_in.score,
         report = null, fail_reason = null
   where o.id = hand_in.order_id and o.files_deleted_at is null and o.delete_requested_at is null
     and (o.status in ('paid', 'failed') or (o.status = 'processing' and o.pause_reason is not null));
  if not found then
    raise exception 'not_allowed';
  end if;
end
$$;
revoke execute on function public.hand_in(uuid, numeric) from public, anon;
grant execute on function public.hand_in(uuid, numeric) to authenticated;

-- 3. "Ready for review" is news from the worker. The operator's own upload needs no email.
--    Everything else is as in 20261227010000_review_fixes.sql.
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
      when 'review' then case when not public.is_admin() then 'ready_for_review' end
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
