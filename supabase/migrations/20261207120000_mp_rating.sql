-- Frog Jump multiplayer rating (Elo), monthly seasons and badges. See docs/mp-wertung.md.
--
-- At the end of a round every opted-in player submits its own view of the final order
-- (session ids). A round is rated once at least two submissions agree on the order; only those
-- submitters are rated, pairwise Elo among them. Like the leaderboard: RLS on, no table rights,
-- only the SECURITY DEFINER functions fj_mp_submit / fj_mp_finalize / fj_mp_leaderboard /
-- fj_mp_profile are callable with the publishable key.

create table public.fj_mp_subs (
  rid        uuid        not null,
  device     uuid        not null,
  sid        text        not null check (char_length(sid) between 1 and 40),
  name       text        not null,
  ord        jsonb       not null,           -- final order: array of session ids, winner first
  ord_hash   text        not null,
  place      integer     not null,           -- 1 = winner (index of sid in ord + 1)
  n          integer     not null,
  stats      jsonb       not null default '{}',   -- own numbers: level, score, scares, eats
  duration_s integer     not null default 0,
  created_at timestamptz not null default now(),
  primary key (rid, device)
);
create index fj_mp_subs_time on public.fj_mp_subs (created_at);
create index fj_mp_subs_device on public.fj_mp_subs (device, created_at desc);

create table public.fj_mp_rounds (
  rid          uuid primary key,
  season       text        not null,
  players      integer     not null,
  results      jsonb       not null,          -- [{ sid, name, place, before, after, delta }]
  badges       jsonb       not null default '[]',   -- [{ sid, badge }]
  finalized_at timestamptz not null default now()
);

create table public.fj_mp_ratings (
  season     text        not null,           -- 'YYYY-MM' (German time)
  device     uuid        not null,
  name       text        not null,
  rating     double precision not null default 1000,
  rounds     integer     not null default 0,
  wins       integer     not null default 0,
  streak     integer     not null default 0, -- wins in a row
  best       double precision not null default 1000,
  updated_at timestamptz not null default now(),
  primary key (season, device)
);
create index fj_mp_ratings_board on public.fj_mp_ratings (season, rating desc);

create table public.fj_mp_badges (
  device    uuid not null,
  badge     text not null,
  season    text not null default '',          -- '' = once ever
  earned_at timestamptz not null default now(),
  primary key (device, badge, season)
);

alter table public.fj_mp_subs    enable row level security;
alter table public.fj_mp_rounds  enable row level security;
alter table public.fj_mp_ratings enable row level security;
alter table public.fj_mp_badges  enable row level security;
revoke all on table public.fj_mp_subs, public.fj_mp_rounds, public.fj_mp_ratings, public.fj_mp_badges from anon, authenticated;

create or replace function public.fj_season(ts timestamptz default now()) returns text
language sql stable set search_path = '' as $$
  select to_char(ts at time zone 'Europe/Berlin', 'YYYY-MM');
$$;

-- public name: the leaderboard's checks (characters, banned words); otherwise "Frosch"
create or replace function public.fj_mp_name(p_name text) returns text
language plpgsql stable security definer set search_path = '' as $$
declare n text := btrim(coalesce(p_name, '')); norm text := public.fj_normalize(n);
begin
  if char_length(n) < 2 or char_length(n) > 16 or n !~ '^[A-Za-zÄÖÜäöüßÀ-ÿ0-9 _-]+$' or char_length(norm) < 2 then return 'Frosch'; end if;
  if exists (select 1 from public.fj_banned_words b
             where (b.match = 'contains' and char_length(public.fj_normalize(b.word)) >= 3 and position(public.fj_normalize(b.word) in norm) > 0)
                or (b.match = 'exact' and public.fj_normalize(b.word) = norm)) then return 'Frosch'; end if;
  return n;
end $$;

-- rating row of a device in a season; a new season starts halfway back towards 1000
create or replace function public.fj_mp_row(p_season text, p_device uuid, p_name text) returns public.fj_mp_ratings
language plpgsql volatile security definer set search_path = '' as $$
declare r public.fj_mp_ratings; prev double precision;
begin
  select * into r from public.fj_mp_ratings where season = p_season and device = p_device;
  if found then return r; end if;
  select rating into prev from public.fj_mp_ratings where device = p_device and season < p_season order by season desc limit 1;
  insert into public.fj_mp_ratings (season, device, name, rating, best)
  values (p_season, p_device, p_name, coalesce(1000 + (prev - 1000) / 2, 1000), coalesce(1000 + (prev - 1000) / 2, 1000))
  returning * into r;
  return r;
end $$;

create or replace function public.fj_mp_submit(
  p_rid uuid, p_device uuid, p_sid text, p_name text, p_order jsonb, p_stats jsonb, p_duration integer
) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  n integer; pl integer;
begin
  if p_rid is null or p_device is null or p_sid is null or jsonb_typeof(p_order) <> 'array' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  n := jsonb_array_length(p_order);
  if n < 2 or n > 10 then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  select i into pl from jsonb_array_elements_text(p_order) with ordinality as t(v, i) where v = p_sid;
  if pl is null then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  if coalesce(p_duration, 0) < 30 then return jsonb_build_object('ok', false, 'error', 'short'); end if;
  if exists (select 1 from public.fj_mp_rounds where rid = p_rid) then return jsonb_build_object('ok', false, 'error', 'late'); end if;
  -- farming brake: at most 50 rated rounds per device and day, 400 submissions per hour overall
  if (select count(*) from public.fj_mp_subs where device = p_device and created_at > now() - interval '1 day') >= 50
     or (select count(*) from public.fj_mp_subs where created_at > now() - interval '1 hour') >= 400 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  delete from public.fj_mp_subs where created_at < now() - interval '30 days';   -- not needed after the rating
  insert into public.fj_mp_subs (rid, device, sid, name, ord, ord_hash, place, n, stats, duration_s)
  values (p_rid, p_device, left(p_sid, 40), public.fj_mp_name(p_name), p_order, md5(p_order::text), pl, n,
          coalesce(p_stats, '{}'), least(coalesce(p_duration, 0), 100000))
  on conflict (rid, device) do nothing;
  return jsonb_build_object('ok', true);
end $$;

-- Rates the round once (idempotent): needs >= 2 submissions with the same order, and either all
-- players of the order submitted or the first submission is >= 5 s old. Returns the results.
create or replace function public.fj_mp_finalize(p_rid uuid) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  rnd public.fj_mp_rounds; h text; cnt integer; total integer; first_at timestamptz;
  sea text := public.fj_season(); m integer;
  s record; o record; ri public.fj_mp_ratings; rj public.fj_mp_ratings;
  k double precision; sum_d double precision; e double precision; sc double precision;
  results jsonb := '[]'; badges jsonb := '[]'; new_r double precision; won boolean;
  ratings jsonb := '{}'; b jsonb; nb jsonb := '[]'; bs text;
begin
  select * into rnd from public.fj_mp_rounds where rid = p_rid;
  if found then return jsonb_build_object('done', true, 'results', rnd.results, 'badges', rnd.badges); end if;
  perform pg_advisory_xact_lock(hashtext(p_rid::text));
  select * into rnd from public.fj_mp_rounds where rid = p_rid;
  if found then return jsonb_build_object('done', true, 'results', rnd.results, 'badges', rnd.badges); end if;

  select ord_hash, count(*), min(created_at), max(n) into h, cnt, first_at, total
  from public.fj_mp_subs where rid = p_rid group by ord_hash order by count(*) desc, min(created_at) limit 1;
  if h is null or cnt < 2 then return jsonb_build_object('done', false, 'waiting', coalesce(cnt, 0)); end if;
  if cnt < total and first_at > now() - interval '5 seconds' then return jsonb_build_object('done', false, 'waiting', cnt); end if;
  m := cnt;

  -- ratings before the round
  for s in select * from public.fj_mp_subs where rid = p_rid and ord_hash = h loop
    ri := public.fj_mp_row(sea, s.device, s.name);
    ratings := ratings || jsonb_build_object(s.device::text, ri.rating);
  end loop;

  for s in select * from public.fj_mp_subs where rid = p_rid and ord_hash = h order by place loop
    select * into ri from public.fj_mp_ratings where season = sea and device = s.device;
    k := case when ri.rounds < 10 then 48 else 32 end;
    sum_d := 0;
    for o in select * from public.fj_mp_subs where rid = p_rid and ord_hash = h and device <> s.device loop
      e := 1 / (1 + power(10, ((ratings ->> o.device::text)::double precision - (ratings ->> s.device::text)::double precision) / 400));
      sc := case when s.place < o.place then 1 when s.place > o.place then 0 else 0.5 end;
      sum_d := sum_d + (sc - e);
      -- giant slayer: beat someone rated >= 150 higher
      if sc = 1 and (ratings ->> o.device::text)::double precision - (ratings ->> s.device::text)::double precision >= 150 then
        badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'giant', 'device', s.device);
      end if;
    end loop;
    new_r := (ratings ->> s.device::text)::double precision + k * sum_d / (m - 1);
    won := s.place = (select min(place) from public.fj_mp_subs where rid = p_rid and ord_hash = h);
    update public.fj_mp_ratings set
      name = s.name, rating = new_r, rounds = rounds + 1, wins = wins + (case when won then 1 else 0 end),
      streak = case when won then streak + 1 else 0 end, best = greatest(best, new_r), updated_at = now()
      where season = sea and device = s.device
      returning * into ri;
    results := results || jsonb_build_object('sid', s.sid, 'name', s.name, 'place', s.place,
      'before', round((ratings ->> s.device::text)::numeric), 'after', round(new_r::numeric),
      'delta', round(new_r::numeric) - round((ratings ->> s.device::text)::numeric), 'rounds', ri.rounds);
    -- badges from this round
    if won then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'first_win', 'device', s.device); end if;
    if ri.streak >= 3 then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'streak3', 'device', s.device); end if;
    if ri.rounds >= 10 then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'regular10', 'device', s.device); end if;
    if won and m >= 6 then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'bigwin', 'device', s.device); end if;
    if coalesce((s.stats ->> 'scares')::int, 0) >= 3 then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'ghostmaster', 'device', s.device); end if;
    if coalesce((s.stats ->> 'eats')::int, 0) >= 5 then badges := badges || jsonb_build_object('sid', s.sid, 'badge', 'glutton', 'device', s.device); end if;
  end loop;

  -- store badges; report only the new ones (first_win once ever, the others once per season)
  begin
    for b in select * from jsonb_array_elements(badges) loop
      bs := case when b ->> 'badge' = 'first_win' then '' else sea end;
      insert into public.fj_mp_badges (device, badge, season) values ((b ->> 'device')::uuid, b ->> 'badge', bs)
      on conflict do nothing;
      if found then nb := nb || jsonb_build_object('sid', b ->> 'sid', 'badge', b ->> 'badge'); end if;
    end loop;
    badges := nb;
  end;

  insert into public.fj_mp_rounds (rid, season, players, results, badges) values (p_rid, sea, m, results, badges);
  return jsonb_build_object('done', true, 'results', results, 'badges', badges);
end $$;

-- season leaderboard (players with >= 5 rounds); awards the champion badge of the previous season
create or replace function public.fj_mp_leaderboard(p_device uuid default null, p_season text default null) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  sea text := coalesce(p_season, public.fj_season());
  prev text := to_char(to_date(sea || '-01', 'YYYY-MM-DD') - interval '1 month', 'YYYY-MM');
  champ public.fj_mp_ratings; lst jsonb; mine jsonb;
begin
  if p_season is null then
    select * into champ from public.fj_mp_ratings where season = prev and rounds >= 5 order by rating desc, updated_at limit 1;
    if found then insert into public.fj_mp_badges (device, badge, season) values (champ.device, 'champion', prev) on conflict do nothing; end if;
  end if;
  with ranked as (
    select r.*, row_number() over (order by r.rating desc, r.updated_at) as rk
    from public.fj_mp_ratings r where r.season = sea and r.rounds >= 5
  )
  select coalesce(jsonb_agg(jsonb_build_object('rank', rk, 'name', name, 'rating', round(rating::numeric), 'rounds', rounds,
           'wins', wins, 'me', device = p_device,
           'badges', (select count(*) from public.fj_mp_badges b where b.device = ranked.device)) order by rk), '[]')
    into lst from ranked where rk <= 20;
  if p_device is not null then
    select jsonb_build_object('rating', round(r.rating::numeric), 'rounds', r.rounds, 'wins', r.wins, 'best', round(r.best::numeric),
             'rank', (select count(*) + 1 from public.fj_mp_ratings q where q.season = sea and q.rounds >= 5 and q.rating > r.rating))
      into mine from public.fj_mp_ratings r where r.season = sea and r.device = p_device;
  end if;
  return jsonb_build_object('season', sea, 'rows', lst, 'mine', mine,
    'champion', (select jsonb_build_object('name', name, 'rating', round(rating::numeric)) from public.fj_mp_ratings
                 where season = prev and rounds >= 5 order by rating desc, updated_at limit 1));
end $$;

-- own badges (all seasons)
create or replace function public.fj_mp_profile(p_device uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('badges', coalesce(jsonb_agg(jsonb_build_object('badge', badge, 'season', season) order by earned_at), '[]'))
  from public.fj_mp_badges where device = p_device;
$$;

revoke all on function public.fj_season(timestamptz) from public, anon, authenticated;
revoke all on function public.fj_mp_name(text) from public, anon, authenticated;
revoke all on function public.fj_mp_row(text, uuid, text) from public, anon, authenticated;
revoke all on function public.fj_mp_submit(uuid, uuid, text, text, jsonb, jsonb, integer) from public;
revoke all on function public.fj_mp_finalize(uuid) from public;
revoke all on function public.fj_mp_leaderboard(uuid, text) from public;
revoke all on function public.fj_mp_profile(uuid) from public;
grant execute on function public.fj_mp_submit(uuid, uuid, text, text, jsonb, jsonb, integer) to anon, authenticated;
grant execute on function public.fj_mp_finalize(uuid) to anon, authenticated;
grant execute on function public.fj_mp_leaderboard(uuid, text) to anon, authenticated;
grant execute on function public.fj_mp_profile(uuid) to anon, authenticated;
