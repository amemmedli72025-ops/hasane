-- =====================================================================
--  AquaGuard AI — Admin elanları (rəsmi bildirişlər)
--  schema.sql artıq işə salınıbsa, yalnız bu faylı işə salın.
--  Supabase → SQL Editor → yapışdırın → Run
-- =====================================================================

create table if not exists public.announcements (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  created_by  uuid default auth.uid() references auth.users (id) on delete set null,
  title       text not null check (char_length(title) between 3 and 120),
  message     text not null check (char_length(message) between 3 and 1000),
  level       text not null default 'warning'
              check (level in ('info', 'warning', 'danger')),
  area_name   text,
  lat         double precision,
  lng         double precision,
  radius_m    integer not null default 500 check (radius_m between 50 and 20000),
  starts_at   timestamptz not null default now(),
  ends_at     timestamptz,
  active      boolean not null default true
);
create index if not exists announcements_live_idx
  on public.announcements (active, starts_at desc);

alter table public.announcements enable row level security;

-- Hamı (daxil olmayan istifadəçilər də) yalnız hazırda qüvvədə olan elanları görür
drop policy if exists "hami aktiv elanlari gorur" on public.announcements;
create policy "hami aktiv elanlari gorur" on public.announcements
  for select to anon, authenticated
  using (active and starts_at <= now() and (ends_at is null or ends_at > now()));

-- Admin hamısını görür, yaradır, dəyişir, silir
drop policy if exists "admin elanlari gorur" on public.announcements;
create policy "admin elanlari gorur" on public.announcements
  for select to authenticated using (public.is_admin());

drop policy if exists "admin elan yaradir" on public.announcements;
create policy "admin elan yaradir" on public.announcements
  for insert to authenticated with check (public.is_admin());

drop policy if exists "admin elan deyisir" on public.announcements;
create policy "admin elan deyisir" on public.announcements
  for update to authenticated using (public.is_admin()) with check (public.is_admin());

drop policy if exists "admin elan silir" on public.announcements;
create policy "admin elan silir" on public.announcements
  for delete to authenticated using (public.is_admin());

do $$ begin
  alter publication supabase_realtime add table public.announcements;
exception when duplicate_object then null; end $$;
