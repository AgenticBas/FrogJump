-- Frog Jump online leaderboard (see docs/rangliste.md)
--
-- Clients never touch the tables directly: RLS is on with no policies, and the
-- publishable key may only call the four SECURITY DEFINER functions below
-- (fj_submit_score, fj_leaderboard, fj_champions, fj_report_score).
-- The word list in public.fj_banned_words is maintained in the dashboard and is
-- deliberately not part of this public repository.

create table public.fj_scores (
  id          bigint generated always as identity primary key,
  name        text        not null,
  name_norm   text        not null,
  score       integer     not null check (score between 0 and 5000000),
  level       smallint    not null check (level between 1 and 25),
  mode        text        not null check (mode in ('grow', 'fixed')),
  won         boolean     not null default false,
  duration_s  integer     not null check (duration_s >= 0),
  device      uuid        not null,          -- random id per installation, no link to a person
  reports     integer     not null default 0,
  hidden      boolean     not null default false,   -- set true in the dashboard to hide an entry
  created_at  timestamptz not null default now()
);
create index fj_scores_board on public.fj_scores (mode, created_at desc) where not hidden;
create index fj_scores_device on public.fj_scores (device, created_at desc);
create index fj_scores_name on public.fj_scores (name_norm, created_at desc);

create table public.fj_banned_words (
  word  text primary key,                     -- written plainly, normalised at check time
  match text not null default 'contains' check (match in ('contains', 'exact'))
);

create table public.fj_reports (
  score_id   bigint not null references public.fj_scores (id) on delete cascade,
  device     uuid   not null,
  created_at timestamptz not null default now(),
  primary key (score_id, device)
);

alter table public.fj_scores       enable row level security;
alter table public.fj_banned_words enable row level security;
alter table public.fj_reports      enable row level security;

-- Lower case, accents and umlauts folded, leetspeak mapped, everything but a-z
-- dropped, ae/oe/ue folded and repeated letters collapsed: "Sch3!ßße" -> "schise".
create or replace function public.fj_normalize(t text) returns text
language sql immutable set search_path = '' as $$
  select regexp_replace(
           regexp_replace(
           regexp_replace(
             translate(
               replace(lower(coalesce(t, '')), 'ß', 'ss'),
               'äöüàáâãåèéêëìíîïòóôõùúûýÿçñ0134578@$!|€',
               'aouaaaaaeeeeiiiioooouuuyycnoieastbasiie'),
             '[^a-z]', '', 'g'),
           '([aou])e', '\1', 'g'),               -- "koenig" = "könig"
           '(.)\1+', '\1', 'g');
$$;

-- Returns null when the name is fine, otherwise an error code for the client.
create or replace function public.fj_check_name(p_name text, p_device uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare
  n text := btrim(coalesce(p_name, ''));
  norm text := public.fj_normalize(n);
begin
  if char_length(n) < 2 or char_length(n) > 16 then return 'name_length'; end if;
  -- letters (incl. umlauts), digits, space, _ and -; no dots, @ or slashes, so no links or e-mail addresses
  if n !~ '^[A-Za-zÄÖÜäöüßÀ-ÿ0-9 _-]+$' then return 'name_chars'; end if;
  if n ~ '[0-9]{5,}' then return 'name_chars'; end if;          -- no phone numbers
  if char_length(norm) < 2 then return 'name_chars'; end if;
  if exists (
    select 1 from public.fj_banned_words b
    -- "contains" only for words that stay at least 3 letters after normalising ("kkk" -> "k" would match everything)
    where (b.match = 'contains' and char_length(public.fj_normalize(b.word)) >= 3 and position(public.fj_normalize(b.word) in norm) > 0)
       or (b.match = 'exact' and public.fj_normalize(b.word) = norm)
  ) then return 'name_banned'; end if;
  -- a name belongs to the device that used it in the last 30 days (no impersonation)
  if exists (
    select 1 from public.fj_scores s
    where s.name_norm = norm and s.device <> p_device and s.created_at > now() - interval '30 days'
  ) then return 'name_taken'; end if;
  return null;
end $$;

create or replace function public.fj_submit_score(
  p_name text, p_score integer, p_level integer, p_mode text,
  p_won boolean, p_duration integer, p_device uuid
) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  err text;
  new_id bigint;
  n text := btrim(coalesce(p_name, ''));
begin
  if p_device is null or p_mode not in ('grow', 'fixed') or p_level is null or p_level < 1 or p_level > 25
     or p_score is null or p_score < 1 or p_duration is null or p_duration < 0 then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  -- plausibility: at least ~5 s per level reached and at most ~60 000 points per level
  if p_duration < (p_level - 1) * 5 or p_score > p_level * 60000 or coalesce(p_won, false) and p_level < 25 then
    return jsonb_build_object('ok', false, 'error', 'implausible');
  end if;
  -- flood protection: per device and globally
  if exists (select 1 from public.fj_scores where device = p_device and created_at > now() - interval '20 seconds')
     or (select count(*) from public.fj_scores where device = p_device and created_at > now() - interval '1 day') >= 40
     or (select count(*) from public.fj_scores where created_at > now() - interval '1 hour') >= 600 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  err := public.fj_check_name(n, p_device);
  if err is not null then return jsonb_build_object('ok', false, 'error', err); end if;

  insert into public.fj_scores (name, name_norm, score, level, mode, won, duration_s, device)
  values (n, public.fj_normalize(n), p_score, p_level, p_mode, coalesce(p_won, false), p_duration, p_device)
  returning id into new_id;
  return jsonb_build_object('ok', true, 'id', new_id);
end $$;

-- Start of the current period in German time.
create or replace function public.fj_period_start(p_period text) returns timestamptz
language sql stable set search_path = '' as $$
  select case p_period
    when 'day'  then date_trunc('day',  now() at time zone 'Europe/Berlin') at time zone 'Europe/Berlin'
    when 'week' then date_trunc('week', now() at time zone 'Europe/Berlin') at time zone 'Europe/Berlin'
    else '-infinity'::timestamptz end;
$$;

-- Best entry per device in [p_from, p_to), ordered by score, then level, then who was first.
create or replace function public.fj_board(p_mode text, p_from timestamptz, p_to timestamptz, p_limit integer)
returns table (rank bigint, id bigint, name text, score integer, level smallint, won boolean, created_at timestamptz, device uuid)
language sql stable security definer set search_path = '' as $$
  with best as (
    select distinct on (s.device) s.*
    from public.fj_scores s
    where s.mode = p_mode and not s.hidden and s.created_at >= p_from and s.created_at < p_to
    order by s.device, s.score desc, s.level desc, s.created_at
  )
  select row_number() over (order by b.score desc, b.level desc, b.created_at), b.id, b.name, b.score, b.level, b.won, b.created_at, b.device
  from best b
  order by b.score desc, b.level desc, b.created_at
  limit least(greatest(coalesce(p_limit, 20), 1), 100);
$$;

-- Public leaderboard: p_period 'day' | 'week' | 'all'. Includes the caller's own rank if outside the list.
create or replace function public.fj_leaderboard(p_mode text, p_period text, p_device uuid default null, p_limit integer default 20)
returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  f timestamptz := public.fj_period_start(p_period);
  rows jsonb;
  mine jsonb;
begin
  select coalesce(jsonb_agg(jsonb_build_object('rank', b.rank, 'id', b.id, 'name', b.name, 'score', b.score,
           'level', b.level, 'won', b.won, 'at', b.created_at, 'me', b.device = p_device) order by b.rank), '[]')
    into rows from public.fj_board(p_mode, f, 'infinity', p_limit) b;
  if p_device is not null then
    select jsonb_build_object('rank', b.rank, 'id', b.id, 'name', b.name, 'score', b.score, 'level', b.level, 'me', true)
      into mine from public.fj_board(p_mode, f, 'infinity', 100000) b where b.device = p_device;
  end if;
  return jsonb_build_object('rows', rows, 'mine', mine);
end $$;

-- Winners: yesterday, last week, and the all-time leader.
create or replace function public.fj_champions(p_mode text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  d timestamptz := public.fj_period_start('day');
  w timestamptz := public.fj_period_start('week');
  pick jsonb;
  res jsonb := '{}';
begin
  select to_jsonb(x) - 'device' into pick from public.fj_board(p_mode, d - interval '1 day', d, 1) x;
  res := res || jsonb_build_object('yesterday', pick);
  select to_jsonb(x) - 'device' into pick from public.fj_board(p_mode, w - interval '7 days', w, 1) x;
  res := res || jsonb_build_object('last_week', pick);
  select to_jsonb(x) - 'device' into pick from public.fj_board(p_mode, '-infinity', 'infinity', 1) x;
  res := res || jsonb_build_object('all_time', pick);
  return res;
end $$;

-- Players with an own visible entry may report another entry once; three reports from
-- different devices hide it until reviewed. Own entries cannot be reported.
create or replace function public.fj_report_score(p_id bigint, p_device uuid) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare cnt integer;
begin
  if p_id is null or p_device is null then return jsonb_build_object('ok', false); end if;
  if not exists (select 1 from public.fj_scores where device = p_device and not hidden)
     or exists (select 1 from public.fj_scores where id = p_id and device = p_device) then
    return jsonb_build_object('ok', false, 'error', 'not_allowed');
  end if;
  if (select count(*) from public.fj_reports where device = p_device and created_at > now() - interval '1 day') >= 20 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  insert into public.fj_reports (score_id, device) select p_id, p_device
    where exists (select 1 from public.fj_scores where id = p_id)
    on conflict do nothing;
  select count(*) into cnt from public.fj_reports where score_id = p_id;
  update public.fj_scores set reports = cnt, hidden = hidden or cnt >= 3 where id = p_id;
  return jsonb_build_object('ok', true);
end $$;

-- Only the four entry points are callable from the outside.
revoke all on function public.fj_normalize(text) from public, anon, authenticated;
revoke all on function public.fj_check_name(text, uuid) from public, anon, authenticated;
revoke all on function public.fj_period_start(text) from public, anon, authenticated;
revoke all on function public.fj_board(text, timestamptz, timestamptz, integer) from public, anon, authenticated;
revoke all on function public.fj_submit_score(text, integer, integer, text, boolean, integer, uuid) from public;
revoke all on function public.fj_leaderboard(text, text, uuid, integer) from public;
revoke all on function public.fj_champions(text) from public;
revoke all on function public.fj_report_score(bigint, uuid) from public;
grant execute on function public.fj_submit_score(text, integer, integer, text, boolean, integer, uuid) to anon, authenticated;
grant execute on function public.fj_leaderboard(text, text, uuid, integer) to anon, authenticated;
grant execute on function public.fj_champions(text) to anon, authenticated;
grant execute on function public.fj_report_score(bigint, uuid) to anon, authenticated;

-- Tables are reachable only through the functions above.
revoke all on table public.fj_scores, public.fj_banned_words, public.fj_reports from anon, authenticated;
