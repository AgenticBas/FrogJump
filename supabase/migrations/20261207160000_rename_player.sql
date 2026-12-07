-- Rename a player: the device's online entries and multiplayer rating rows take the new name,
-- so one player never shows up under two names after changing the profile name (docs/profil.md).
-- Same name checks as fj_submit_score (length, characters, banned words, a name belongs to the
-- device that used it in the last 30 days). The device id is never shown publicly, so knowing it
-- is what identifies the owner of the entries. Renames are throttled per device and globally.

create table public.fj_renames (
  device     uuid        not null,
  created_at timestamptz not null default now()
);
create index fj_renames_device on public.fj_renames (device, created_at desc);
alter table public.fj_renames enable row level security;
revoke all on table public.fj_renames from anon, authenticated;

create or replace function public.fj_rename_player(p_device uuid, p_name text) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  n text := regexp_replace(btrim(coalesce(p_name, '')), '\s+', ' ', 'g');
  norm text := public.fj_normalize(n);
  err text;
  cnt_scores integer := 0;
  cnt_mp integer := 0;
begin
  if p_device is null then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  err := public.fj_check_name(n, p_device);
  if err is not null then return jsonb_build_object('ok', false, 'error', err); end if;
  -- nothing stored for this device: the name is fine, nothing to change, nothing logged
  if not exists (select 1 from public.fj_scores where device = p_device)
     and not exists (select 1 from public.fj_mp_ratings where device = p_device) then
    return jsonb_build_object('ok', true, 'scores', 0, 'rating', 0);
  end if;
  -- already called like this everywhere: nothing to do
  if not exists (select 1 from public.fj_scores where device = p_device and name is distinct from n)
     and not exists (select 1 from public.fj_mp_ratings where device = p_device and name is distinct from n) then
    return jsonb_build_object('ok', true, 'scores', 0, 'rating', 0);
  end if;
  if (select count(*) from public.fj_renames where device = p_device and created_at > now() - interval '1 day') >= 10
     or (select count(*) from public.fj_renames where created_at > now() - interval '1 hour') >= 300 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  delete from public.fj_renames where created_at < now() - interval '2 days';
  insert into public.fj_renames (device) values (p_device);

  update public.fj_scores set name = n, name_norm = norm where device = p_device and name is distinct from n;
  get diagnostics cnt_scores = row_count;
  update public.fj_mp_ratings set name = n where device = p_device and name is distinct from n;
  get diagnostics cnt_mp = row_count;
  return jsonb_build_object('ok', true, 'scores', cnt_scores, 'rating', cnt_mp);
end $$;

revoke all on function public.fj_rename_player(uuid, text) from public;
grant execute on function public.fj_rename_player(uuid, text) to anon, authenticated;
