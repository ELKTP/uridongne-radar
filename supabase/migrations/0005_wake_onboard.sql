-- 2026-12-05: 가입 즉시 반응. 누군가 거주 지역이나 관심 지역을 고르는 순간, DB 가 GitHub 의
-- '새 지역의 첫 조사' 실행을 직접 깨운다. (지금은 PC 가 30분마다 깨우는 방식이라 PC 가 꺼지면 멈춘다.)
--
-- 순서
--  1. GitHub 에서 토큰을 만든다 (docs/07 의 안내).
--  2. Supabase 의 SQL Editor 에서 아래 한 줄을 실행해 토큰을 금고(Vault)에 넣는다.
--     이 줄은 파일로 저장하거나 커밋하지 않는다. '여기에_토큰' 자리에 토큰을 붙여 넣는다.
--
--        select vault.create_secret('여기에_토큰', 'github_wake_token', 'GitHub 실행을 깨우는 토큰');
--
--  3. 이 파일의 나머지를 통째로 붙여 넣고 Run 을 누른다. 여러 번 실행해도 안전하다.
--
-- 토큰은 금고에만 있고 이 파일과 코드에는 없다. 요청은 행이 저장된 뒤에 비동기로 나가므로
-- GitHub 가 응답하지 않아도 가입과 저장은 그대로 된다. 금고에 토큰이 없으면 아무 일도 하지 않는다.

create extension if not exists pg_net with schema extensions;

create or replace function public.wake_onboard()
  returns trigger
  language plpgsql
  security definer
  set search_path = ''
as $$
declare
  token text;
begin
  select decrypted_secret into token from vault.decrypted_secrets where name = 'github_wake_token' limit 1;
  if token is null then
    return new;
  end if;
  perform net.http_post(
    url := 'https://api.github.com/repos/ELKTP/uridongne-radar/actions/workflows/onboard.yml/dispatches',
    body := '{"ref": "main"}'::jsonb,
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || token,
      'Accept', 'application/vnd.github+json',
      'Content-Type', 'application/json',
      'User-Agent', 'uridongne-radar'
    ),
    timeout_milliseconds := 5000
  );
  return new;
exception when others then
  return new;                                  -- 깨우기에 실패해도 가입·저장을 막지 않는다
end;
$$;

revoke all on function public.wake_onboard() from public, anon, authenticated;

drop trigger if exists profile_wake_onboard_insert on public.profile;
create trigger profile_wake_onboard_insert
  after insert on public.profile
  for each row
  when (new.home_dong is not null)
  execute function public.wake_onboard();

drop trigger if exists profile_wake_onboard_update on public.profile;
create trigger profile_wake_onboard_update
  after update of home_dong, regions on public.profile
  for each row
  when (old.home_dong is distinct from new.home_dong or old.regions is distinct from new.regions)
  execute function public.wake_onboard();
