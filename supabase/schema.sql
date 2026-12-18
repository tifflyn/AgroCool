-- AgroCool Bio-vault — Supabase Postgres Schema & Read-Only RLS
-- Project: AgroCool (dqsbyampdopmislvhqwf)

create table if not exists public.readings (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  crate_id text not null default 'crate-01',
  batch_id text not null,
  temp real not null,
  rh real not null constraint readings_rh_range check (rh >= 0 and rh <= 100),
  gas real not null constraint readings_gas_nonneg check (gas >= 0),
  thermal_hours real not null default 0 constraint readings_thermal_nonneg check (thermal_hours >= 0),
  remaining_hours real constraint readings_rem_nonneg check (remaining_hours is null or remaining_hours >= 0)
);

create index if not exists readings_batch_created_idx
  on public.readings (batch_id, created_at asc);

create index if not exists readings_crate_created_desc_idx
  on public.readings (crate_id, created_at desc);

alter table public.readings enable row level security;

-- Publishable/anon key is strictly read-only; ESP32 writes go through the ingest-reading Edge Function.
revoke all on public.readings from anon, authenticated;
grant usage on schema public to anon, authenticated;
grant select on public.readings to anon, authenticated;

do $$
begin
  if not exists (
    select 1 from pg_policies
    where schemaname = 'public'
      and tablename = 'readings'
      and policyname = 'readings_public_read'
  ) then
    create policy "readings_public_read"
      on public.readings
      for select
      to anon, authenticated
      using (true);
  end if;
end $$;
