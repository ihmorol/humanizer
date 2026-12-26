-- Plan 6: the fixes from the review. Safe on a database that already holds orders.

-- 1. A new notice: StealthWriter gives no result for one order, while the others go on.
alter table public.notices drop constraint notices_kind_check;
alter table public.notices add constraint notices_kind_check
  check (kind in (
    'payment_to_check', 'ready_for_review', 'order_failed',                               -- to the operator
    'stealthwriter_stopped', 'order_stuck', 'engines_paused', 'no_engine', 'budget_spent', -- to the operator, from the worker
    'payment_confirmed', 'payment_rejected', 'delivered', 'refunded'));                   -- to the customer
