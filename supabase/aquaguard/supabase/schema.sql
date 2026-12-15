-- =====================================================================
--  AquaGuard AI — Supabase sxemi
--  Supabase → SQL Editor → bu faylın hamısını yapışdırıb "Run" basın.
-- =====================================================================

-- 1) Adminlər siyahısı ------------------------------------------------
create table if not exists public.admin_users (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  created_at timestamptz not null default now()
);
alter table public.admin_users enable row level security;

-- Daxil olmuş istifadəçi admindirmi?
create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (select 1 from public.admin_users where user_id = auth.uid());
$$;
grant execute on function public.is_admin() to anon, authenticated;

drop policy if exists "admin oz qeydini gorur" on public.admin_users;
create policy "admin oz qeydini gorur" on public.admin_users
  for select to authenticated using (user_id = auth.uid());

-- 2) Vətəndaş bildirişləri --------------------------------------------
create table if not exists public.reports (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  type        text not null default 'other'
              check (type in ('leak', 'burst', 'flood', 'other')),
  urgency     text not null default 'medium'
              check (urgency in ('low', 'medium', 'high')),
  description text,                 -- AI-ın təhlili
  note        text,                 -- vətəndaşın qeydi
  lat         double precision,
  lng         double precision,
  photo_path  text,                 -- Storage-dakı fayl yolu
  status      text not null default 'new'
              check (status in ('new', 'in_progress', 'resolved', 'rejected')),
  admin_note  text,
  updated_at  timestamptz not null default now()
);
create index if not exists reports_created_idx on public.reports (created_at desc);

alter table public.reports enable row level security;

-- Vətəndaşlar birbaşa yazmır: yazmanı backend secret açarla edir (RLS-i keçir).
-- Adminlər oxuyur və statusu dəyişir.
drop policy if exists "admin oxuyur" on public.reports;
create policy "admin oxuyur" on public.reports
  for select to authenticated using (public.is_admin());

drop policy if exists "admin yenileyir" on public.reports;
create policy "admin yenileyir" on public.reports
  for update to authenticated using (public.is_admin()) with check (public.is_admin());

drop policy if exists "admin silir" on public.reports;
create policy "admin silir" on public.reports
  for delete to authenticated using (public.is_admin());

create or replace function public.touch_updated_at()
returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end; $$;

drop trigger if exists reports_touch on public.reports;
create trigger reports_touch before update on public.reports
  for each row execute function public.touch_updated_at();

-- Admin panelində yeni bildirişlər canlı görünsün
do $$ begin
  alter publication supabase_realtime add table public.reports;
exception when duplicate_object then null; end $$;

-- 3) Şəkillər üçün gizli bucket ---------------------------------------
insert into storage.buckets (id, name, public)
values ('report-photos', 'report-photos', false)
on conflict (id) do nothing;

drop policy if exists "admin sekilleri gorur" on storage.objects;
create policy "admin sekilleri gorur" on storage.objects
  for select to authenticated
  using (bucket_id = 'report-photos' and public.is_admin());

drop policy if exists "admin sekilleri silir" on storage.objects;
create policy "admin sekilleri silir" on storage.objects
  for delete to authenticated
  using (bucket_id = 'report-photos' and public.is_admin());

-- 4) İlk admini təyin etmək -------------------------------------------
-- Authentication → Users → "Add user" ilə istifadəçi yaradın, sonra:
--   insert into public.admin_users (user_id)
--   select id from auth.users where email = 'admin@example.com';
