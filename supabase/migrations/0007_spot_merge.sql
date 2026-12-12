-- 2026-12-08: 관심 장소(spot) 통합. 같은 건물·공원의 세부 공간을 대표 관심 장소 하나로 합친다.
-- Supabase 화면의 SQL Editor 에 통째로 붙여 넣고 Run 을 누른다. 여러 번 실행해도 안전하다.

-- 1. 합쳐진 관심 장소는 지우지 않고 'merged' 로 표시하고, 어디로 합쳐졌는지 남긴다.
alter table spot add column if not exists merged_into text references spot(id);
alter table spot drop constraint if exists spot_status_check;
alter table spot add constraint spot_status_check check (status in ('pending', 'active', 'merged'));

-- 2. 합쳐진 것을 빼고 읽는 조회가 빨라지게 한다.
create index if not exists spot_merged_into_idx on spot (merged_into) where merged_into is not null;

-- 3. (2026-12-12 추가) 원문 표를 출처별로 읽을 때 5만 줄을 다 훑다가 시간 초과로 끊기는 것을 막는다.
create index if not exists raw_document_source_idx on raw_document (source_id);
