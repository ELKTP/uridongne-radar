-- 2026-12-05: 금지 사항 재점검에서 나온 보완.
-- Supabase 화면의 SQL Editor 에 통째로 붙여 넣고 Run 을 누른다. 여러 번 실행해도 안전하다.

-- 1. 관심 지역은 5곳까지. 지역마다 유료 탐색이 생기므로 화면뿐 아니라 DB 에서도 막는다.
alter table profile drop constraint if exists profile_regions_max;
alter table profile add constraint profile_regions_max check (cardinality(regions) <= 5);

-- 2. 탈퇴(내 기록 지우기)할 때 본인이 보낸 장소 제안도 지울 수 있게 한다.
drop policy if exists spot_request_own_delete on spot_request;
create policy spot_request_own_delete on spot_request for delete to authenticated
  using (user_id = auth.uid());
grant delete on spot_request to authenticated;
