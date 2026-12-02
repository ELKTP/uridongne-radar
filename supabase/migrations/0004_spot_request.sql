-- 2026-12-03: 이용자가 새 관심 장소를 제안하는 표.
-- Supabase 화면의 SQL Editor 에 통째로 붙여 넣고 Run 을 누른다. 여러 번 실행해도 안전하다.
-- 제안은 운영자가 운영 화면에서 승인해야 spot 이 된다(공개 장소만 받는다. 개인의 집·사업장은 받지 않는다).

create table if not exists spot_request (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  region_id   text not null references region(id),
  name        text not null check (char_length(name) between 2 and 40),
  note        text check (note is null or char_length(note) <= 200),
  status      text not null default 'open' check (status in ('open','approved','rejected')),
  reply       text,                            -- 받지 않은 까닭 (운영자가 적음)
  spot_id     text references spot(id),        -- 승인되어 만들어진 spot
  created_at  timestamptz not null default now()
);
alter table spot_request enable row level security;

-- 본인의 제안만 보고, 본인 이름으로 '접수' 상태로만 넣을 수 있다. 고치거나 지우지는 못한다.
drop policy if exists spot_request_own_read on spot_request;
create policy spot_request_own_read on spot_request for select to authenticated
  using (user_id = auth.uid());
drop policy if exists spot_request_own_insert on spot_request;
create policy spot_request_own_insert on spot_request for insert to authenticated
  with check (user_id = auth.uid() and status = 'open' and reply is null and spot_id is null);

grant select, insert on spot_request to authenticated;
grant all on spot_request to service_role;
