-- Ranking: level first, then points, then who was first (also for "best entry per device").
create or replace function public.fj_board(p_mode text, p_from timestamptz, p_to timestamptz, p_limit integer)
returns table (rank bigint, id bigint, name text, score integer, level smallint, won boolean, created_at timestamptz, device uuid)
language sql stable security definer set search_path = '' as $$
  with best as (
    select distinct on (s.device) s.*
    from public.fj_scores s
    where s.mode = p_mode and not s.hidden and s.created_at >= p_from and s.created_at < p_to
    order by s.device, s.level desc, s.score desc, s.created_at
  )
  select row_number() over (order by b.level desc, b.score desc, b.created_at), b.id, b.name, b.score, b.level, b.won, b.created_at, b.device
  from best b
  order by b.level desc, b.score desc, b.created_at
  limit least(greatest(coalesce(p_limit, 20), 1), 100);
$$;
revoke all on function public.fj_board(text, timestamptz, timestamptz, integer) from public, anon, authenticated;
