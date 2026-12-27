-- applied.sql: which migrations does this database have? One row for each.
-- python3 -m worker.golive asks this, runs the files that are missing, and records what it runs.
-- The first files were run by hand in the SQL editor and nothing recorded them, so what each one
-- made shows that it is in. A later migration needs no line here: go-live runs and records it.
select version from supabase_migrations.schema_migrations
union
select version from (values
  ('20261214120000', to_regclass('public.orders') is not null),
  ('20261214150000', not has_function_privilege('anon', to_regprocedure('public.is_admin()'), 'execute')),
  ('20261218120000', to_regprocedure('public.admin_orders()') is not null),
  ('20261224010000', to_regclass('public.notices') is not null),
  ('20261227010000', exists (
    select 1 from pg_catalog.pg_attribute
     where attrelid = to_regclass('public.orders') and attname = 'trx_rejections' and not attisdropped))
) as mark (version, present)
where present
order by version;
