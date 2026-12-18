-- report and fail_reason are for the operator only.
--
-- The fusion engine writes the "Things to check" list from untrusted text (the customer's
-- document and the StealthWriter copies), and the worker copies it into report. If a
-- customer could read report, text hidden in one document could carry files the engine
-- read on the worker PC, other customers' documents included, straight into that
-- customer's own row, before the operator reviews anything (G2.1, G4.1, G7.3).
--
-- Customers read every other column of their own orders. Admins read every column of
-- every order through admin_orders(). Keep the column list in step with CUSTOMER_COLUMNS
-- in web/lib/orders.ts (web/tests/db.test.ts checks it).
revoke select on public.orders from authenticated;
grant select (id, user_id, email, status, kind, filename, words, price_bdt, input_path, output_path,
              trx_id, trx_rejected_at, score, refund_bdt, created_at, paid_at, delivered_at, files_deleted_at)
  on public.orders to authenticated;

-- Every column of every order, for admins; no rows for anyone else.
create function public.admin_orders() returns setof public.orders
language sql stable security definer set search_path = ''
as $$
  select * from public.orders where public.is_admin()
$$;
revoke execute on function public.admin_orders() from public, anon;
grant execute on function public.admin_orders() to authenticated;

-- One uploaded file, one order: a double click on "Continue" can't make two.
create unique index orders_input_path on public.orders (input_path);
