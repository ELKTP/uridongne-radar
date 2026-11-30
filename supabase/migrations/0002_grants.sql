-- 테이블 접근 권한.
-- 새 Supabase 프로젝트는 SQL 로 만든 테이블에 권한을 자동으로 주지 않는다.
-- 권한(GRANT)은 "이 역할이 이 테이블을 건드릴 수 있는가"이고,
-- 행 수준 보안(0001 의 정책)은 "그중 어느 행을 볼 수 있는가"다. 둘 다 통과해야 한다.

grant usage on schema public to anon, authenticated, service_role;

-- 수집·처리(비밀 키): 모든 테이블
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;
alter default privileges in schema public grant all on tables to service_role;
alter default privileges in schema public grant all on sequences to service_role;

-- 공개 데이터: 누구나 읽기만
grant select on region, place, spot, item, item_link, detail_line, metric_daily
  to anon, authenticated;

-- 제보·신고·주최 측 요청: 누구나 접수만 (읽기 권한 없음)
grant insert on report, organizer_request to anon, authenticated;

-- 사용자 데이터: 로그인한 본인만 (행 제한은 0001 의 정책이 맡는다)
grant select, insert, update, delete on profile, user_spot, saved_item, push_subscription
  to authenticated;
grant select, update on notification to authenticated;

-- 그 밖의 테이블(source, raw_document, mention, candidate, field_evidence, status_log,
-- review_task, llm_decision, fetch_log, usage_log, region_request)은 anon·authenticated 에
-- 아무 권한도 주지 않는다.
