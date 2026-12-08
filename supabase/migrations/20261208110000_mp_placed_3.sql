-- Lower the season-list threshold from 5 to 3 rated rounds (client: FJBoard.PLACED).

-- season leaderboard (players with >= 3 rounds); awards the champion badge of the previous season
create or replace function public.fj_mp_leaderboard(p_device uuid default null, p_season text default null) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  sea text := coalesce(p_season, public.fj_season());
  prev text := to_char(to_date(sea || '-01', 'YYYY-MM-DD') - interval '1 month', 'YYYY-MM');
  champ public.fj_mp_ratings; lst jsonb; mine jsonb;
begin
  if p_season is null then
    select * into champ from public.fj_mp_ratings where season = prev and rounds >= 3 order by rating desc, updated_at limit 1;
    if found then insert into public.fj_mp_badges (device, badge, season) values (champ.device, 'champion', prev) on conflict do nothing; end if;
  end if;
  with ranked as (
    select r.*, row_number() over (order by r.rating desc, r.updated_at) as rk
    from public.fj_mp_ratings r where r.season = sea and r.rounds >= 3
  )
  select coalesce(jsonb_agg(jsonb_build_object('rank', rk, 'name', name, 'rating', round(rating::numeric), 'rounds', rounds,
           'wins', wins, 'me', device = p_device,
           'badges', (select count(*) from public.fj_mp_badges b where b.device = ranked.device)) order by rk), '[]')
    into lst from ranked where rk <= 20;
  if p_device is not null then
    select jsonb_build_object('rating', round(r.rating::numeric), 'rounds', r.rounds, 'wins', r.wins, 'best', round(r.best::numeric),
             'rank', (select count(*) + 1 from public.fj_mp_ratings q where q.season = sea and q.rounds >= 3 and q.rating > r.rating))
      into mine from public.fj_mp_ratings r where r.season = sea and r.device = p_device;
  end if;
  return jsonb_build_object('season', sea, 'rows', lst, 'mine', mine,
    'champion', (select jsonb_build_object('name', name, 'rating', round(rating::numeric)) from public.fj_mp_ratings
                 where season = prev and rounds >= 3 order by rating desc, updated_at limit 1));
end $$;
