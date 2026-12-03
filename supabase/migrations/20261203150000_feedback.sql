-- Frog Jump feedback (bug reports, ideas, praise). Write-only for players:
-- RLS on without policies, no table rights for anon/authenticated, one entry point.
-- Sebastian reads and ticks off entries in the dashboard (Table Editor -> fj_feedback).

create table public.fj_feedback (
  id         bigint generated always as identity primary key,
  kind       text        not null check (kind in ('bug', 'idea', 'praise', 'other')),
  message    text        not null check (char_length(message) between 3 and 1000),
  version    text        not null default '' check (char_length(version) <= 20),
  platform   text        not null default '' check (char_length(platform) <= 20),   -- web | webapp | apk
  client     text        not null default '' check (char_length(client) <= 60),     -- coarse: "Android · Chrome · 390×844"
  device     uuid        not null,
  done       boolean     not null default false,   -- tick off in the dashboard
  note       text,                                  -- own notes
  created_at timestamptz not null default now()
);
create index fj_feedback_open on public.fj_feedback (created_at desc) where not done;
create index fj_feedback_device on public.fj_feedback (device, created_at desc);

alter table public.fj_feedback enable row level security;
revoke all on table public.fj_feedback from anon, authenticated;

create or replace function public.fj_submit_feedback(
  p_kind text, p_message text, p_version text, p_platform text, p_client text, p_device uuid
) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  m text := btrim(coalesce(p_message, ''));
begin
  if p_device is null or p_kind not in ('bug', 'idea', 'praise', 'other') then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if char_length(m) < 3 then return jsonb_build_object('ok', false, 'error', 'short'); end if;
  if char_length(m) > 1000 then return jsonb_build_object('ok', false, 'error', 'long'); end if;
  -- flood protection: per device 1 per 30 s and 10 per day, globally 200 per hour
  if exists (select 1 from public.fj_feedback where device = p_device and created_at > now() - interval '30 seconds')
     or (select count(*) from public.fj_feedback where device = p_device and created_at > now() - interval '1 day') >= 10
     or (select count(*) from public.fj_feedback where created_at > now() - interval '1 hour') >= 200 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  insert into public.fj_feedback (kind, message, version, platform, client, device)
  values (p_kind, m, left(coalesce(p_version, ''), 20), left(coalesce(p_platform, ''), 20), left(coalesce(p_client, ''), 60), p_device);
  return jsonb_build_object('ok', true);
end $$;

revoke all on function public.fj_submit_feedback(text, text, text, text, text, uuid) from public;
grant execute on function public.fj_submit_feedback(text, text, text, text, text, uuid) to anon, authenticated;
