-- 2026-12-03: 관심 지역과 검색어 성과 기록.
-- Supabase 화면의 SQL Editor 에 통째로 붙여 넣고 Run 을 누른다. 여러 번 실행해도 안전하다.

-- 1. 관심 지역: 거주 지역(home_dong 칸에 지역 id 로 둠) 말고 더 보고 싶은 지역들.
alter table profile add column if not exists regions text[] not null default '{}';

-- 2. 검색어별 성과: 계속 새 주소가 없는 검색어는 쉬었다가 돌려 검색 비용을 줄인다.
create table if not exists search_query_stat (
  spot_id      text not null references spot(id),
  query_key    text not null,                  -- 검색어의 종류 (예: '팝업 플리마켓')
  last_run_on  date not null,
  runs         integer not null default 0,
  new_urls     integer not null default 0,     -- 지금까지 찾은 새 주소 수
  empty_streak integer not null default 0,     -- 연속으로 새 주소가 없던 횟수
  primary key (spot_id, query_key)
);
alter table search_query_stat enable row level security;   -- 정책 없음: 서비스 키로만 접근
grant all on search_query_stat to service_role;
