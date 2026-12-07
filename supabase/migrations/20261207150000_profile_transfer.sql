-- Frog Jump: move a device profile to another device with a short code (see docs/profil.md)
--
-- The old device uploads its profile (name, achievements, local best lists) and gets an
-- 8-character code (XXXX-XXXX). The new device enters the code within 10 minutes and
-- receives the payload plus the old device id, so leaderboard name reservation, Elo and
-- badges follow. A code works once; the payload is wiped when it is redeemed and the row
-- is deleted after 10 minutes at the latest. No e-mail, no account.
--
-- Clients never touch the tables directly: RLS is on with no policies, and the publishable
-- key may only call fj_profile_code_create and fj_profile_code_redeem.

create table public.fj_profile_codes (
  code       text        primary key check (code ~ '^[A-HJ-NP-Z2-9]{8}$'),
  device     uuid        not null,
  payload    jsonb,                            -- null once redeemed
  created_at timestamptz not null default now(),
  used       boolean     not null default false
);
create index fj_profile_codes_time on public.fj_profile_codes (created_at);
create index fj_profile_codes_device on public.fj_profile_codes (device);

-- Log for rate limits (codes created, redeem attempts); rows older than one day are removed.
create table public.fj_profile_attempts (
  id         bigint generated always as identity primary key,
  kind       text        not null check (kind in ('create', 'redeem')),
  device     uuid        not null,
  ok         boolean     not null default false,
  created_at timestamptz not null default now()
);
create index fj_profile_attempts_time on public.fj_profile_attempts (kind, created_at);
create index fj_profile_attempts_device on public.fj_profile_attempts (device, kind, created_at);

alter table public.fj_profile_codes    enable row level security;
alter table public.fj_profile_attempts enable row level security;

-- Random 8-character code from an alphabet without 0/O, 1/I (32 letters: unbiased with byte % 32).
-- gen_random_uuid() is core PostgreSQL (13+); its bytes 0-5 and 9-15 are fully random.
create or replace function public.fj_profile_new_code() returns text
language plpgsql volatile set search_path = '' as $$
declare
  alphabet constant text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  b bytea;
  c text;
  idx constant int[] := array[0, 1, 2, 3, 4, 5, 9, 10];
  i int;
begin
  loop
    b := decode(replace(pg_catalog.gen_random_uuid()::text, '-', ''), 'hex');
    c := '';
    foreach i in array idx loop
      c := c || substr(alphabet, get_byte(b, i) % 32 + 1, 1);
    end loop;
    exit when not exists (select 1 from public.fj_profile_codes where code = c);
  end loop;
  return c;
end $$;

-- Old device: store the payload and return a code, valid 10 minutes, single use.
create or replace function public.fj_profile_code_create(p_device uuid, p_payload jsonb) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  c text;
begin
  if p_device is null or p_payload is null or jsonb_typeof(p_payload) <> 'object' then
    return jsonb_build_object('ok', false, 'error', 'invalid');
  end if;
  if octet_length(p_payload::text) > 16384 then
    return jsonb_build_object('ok', false, 'error', 'too_big');
  end if;
  -- housekeeping: expired codes and old log rows
  delete from public.fj_profile_codes where created_at < now() - interval '10 minutes';
  delete from public.fj_profile_attempts where created_at < now() - interval '1 day';
  -- flood protection: 5 codes per device and hour, 500 codes per hour in total
  if (select count(*) from public.fj_profile_attempts
        where kind = 'create' and device = p_device and created_at > now() - interval '1 hour') >= 5
     or (select count(*) from public.fj_profile_attempts
        where kind = 'create' and created_at > now() - interval '1 hour') >= 500 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  insert into public.fj_profile_attempts (kind, device, ok) values ('create', p_device, true);
  -- one open code per device: a new code replaces the previous one
  delete from public.fj_profile_codes where device = p_device;
  c := public.fj_profile_new_code();
  insert into public.fj_profile_codes (code, device, payload) values (c, p_device, p_payload);
  return jsonb_build_object('ok', true, 'code', substr(c, 1, 4) || '-' || substr(c, 5, 4), 'expires_in', 600);
end $$;

-- New device: redeem a code. Returns the old device id and the payload, once.
create or replace function public.fj_profile_code_redeem(p_code text, p_device uuid) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  c text := upper(regexp_replace(coalesce(p_code, ''), '[\s-]', '', 'g'));
  r public.fj_profile_codes;
begin
  if p_device is null then return jsonb_build_object('ok', false, 'error', 'invalid'); end if;
  -- brute-force protection: 10 attempts per device and hour, 300 failed attempts per hour in total
  if (select count(*) from public.fj_profile_attempts
        where kind = 'redeem' and device = p_device and created_at > now() - interval '1 hour') >= 10
     or (select count(*) from public.fj_profile_attempts
        where kind = 'redeem' and not ok and created_at > now() - interval '1 hour') >= 300 then
    return jsonb_build_object('ok', false, 'error', 'rate');
  end if;
  if c !~ '^[A-HJ-NP-Z2-9]{8}$' then
    insert into public.fj_profile_attempts (kind, device, ok) values ('redeem', p_device, false);
    return jsonb_build_object('ok', false, 'error', 'not_found');
  end if;
  select * into r from public.fj_profile_codes
    where code = c and not used and created_at > now() - interval '10 minutes'
    for update;
  if not found then
    insert into public.fj_profile_attempts (kind, device, ok) values ('redeem', p_device, false);
    return jsonb_build_object('ok', false, 'error', 'not_found');
  end if;
  if r.device = p_device then
    return jsonb_build_object('ok', false, 'error', 'same_device');
  end if;
  update public.fj_profile_codes set used = true, payload = null where code = c;
  insert into public.fj_profile_attempts (kind, device, ok) values ('redeem', p_device, true);
  return jsonb_build_object('ok', true, 'device', r.device, 'payload', r.payload);
end $$;

-- Only the two entry points are callable from the outside.
revoke all on function public.fj_profile_new_code() from public, anon, authenticated;
revoke all on function public.fj_profile_code_create(uuid, jsonb) from public;
revoke all on function public.fj_profile_code_redeem(text, uuid) from public;
grant execute on function public.fj_profile_code_create(uuid, jsonb) to anon, authenticated;
grant execute on function public.fj_profile_code_redeem(text, uuid) to anon, authenticated;

-- Tables are reachable only through the functions above.
revoke all on table public.fj_profile_codes, public.fj_profile_attempts from anon, authenticated;
