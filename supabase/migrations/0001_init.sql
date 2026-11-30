-- 우리동네레이다: 초기 데이터 모델 (docs/03-데이터모델.md)
-- 날짜 계산은 한국 시간(Asia/Seoul) 기준이다. 시각은 timestamptz 로 저장한다.
-- 모든 테이블에 행 수준 보안(RLS)을 켠다. 정책이 없는 테이블은 서비스 키로만 접근된다.

create extension if not exists pgcrypto;

-- ───────────────────────── 1. 수집·처리 테이블 ─────────────────────────

create table region (
  id            text primary key,                 -- 예: seoul-jongno
  name          text not null,
  status        text not null default 'pilot'
                check (status in ('pilot','building','running','waiting')),
  path_rate     numeric,                          -- 경로 지정률
  uptime_rate   numeric,                          -- 가동률
  created_at    timestamptz not null default now()
);

create table source (
  id              text primary key,               -- registry.yaml 의 id
  region_id       text not null references region(id),
  group_name      text not null,
  org             text not null,
  name            text not null,
  url             text,
  url_checked     boolean not null default false,
  paths           text[] not null check (cardinality(paths) >= 1),   -- 목표 경로(앞)와 대체 경로(뒤)
  path_now        text not null
                  check (path_now in ('api','feed','crawl','inbox','manual','request')),
  cadence         text,
  run_env         text not null check (run_env in ('pc','actions','human')),
  automate_at     text,
  robots_status   text check (robots_status in ('allowed','disallowed','unknown')),
  robots_checked_on date,
  kogl_type       text,                           -- 공공누리 유형
  official_basis  text,                           -- 공식성 근거
  last_success_at timestamptz,                    -- 마지막 성공 수집 시각
  last_checked_at timestamptz,                    -- 마지막 점검 시각 (사람 확인 포함)
  status          text not null default 'running'
                  check (status in ('running','stopped','url_unknown')),
  added_by        text not null default 'seed'
                  check (added_by in ('seed','trace','repeat_source')),
  notes           text,
  created_at      timestamptz not null default now()
);

create table spot (
  id              text primary key,
  region_id       text not null references region(id),
  name            text not null,
  aliases         text[] not null default '{}',
  type            text,
  site            text,
  hashtags        text[] not null default '{}',
  grade           text not null default '하' check (grade in ('상','중','하')),
  status          text not null default 'pending' check (status in ('pending','active')),
  dong            text,
  registrant_count integer not null default 0,
  last_discovered_at timestamptz,                 -- 마지막 탐색 시각
  created_at      timestamptz not null default now()
);

create table place (
  id            text primary key,
  region_id     text not null references region(id),
  name          text not null,
  aliases       text[] not null default '{}',
  address       text,
  lat           double precision not null,
  lng           double precision not null,
  coord_source  text not null check (coord_source in ('seoul_api','public_data','operator')),
  spot_id       text references spot(id),
  created_at    timestamptz not null default now()
);

create table raw_document (
  id            uuid primary key default gen_random_uuid(),
  source_id     text references source(id),
  url           text not null,                    -- 정규화한 주소 (세션 문자열 제거)
  external_id   text,                             -- API 기록의 고유 번호
  fetched_at    timestamptz not null default now(),
  title         text,
  posted_on     date,
  body_text     text,                             -- 기사·검색 결과의 본문은 저장하지 않는다 (null)
  body_hash     text not null,
  attachments   jsonb not null default '[]',      -- [{name, type, hash, text}]
  kind          text not null check (kind in ('notice','mention_source','api_record')),
  unique (url, body_hash)                         -- 같은 글을 다시 처리해도 중복 없음
);

create table candidate (
  id              uuid primary key default gen_random_uuid(),
  region_id       text not null references region(id),
  name_norm       text not null,
  start_date      date,
  end_date        date,
  place_text      text,
  place_id        text references place(id),
  spot_id         text references spot(id),
  status          text not null default 'new'
                  check (status in ('new','hold','excluded','needs_review','promoted')),
  independent_count integer not null default 0,
  hold_until      date,
  trace_log       jsonb not null default '[]',    -- 역추적 시도 기록
  next_review_at  timestamptz,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create table item (
  id              uuid primary key default gen_random_uuid(),
  region_id       text not null references region(id),
  source_id       text references source(id),
  external_id     text,                           -- 공공 API 의 고유 번호
  category        text not null check (category in
                  ('public_event','benefit','private_public_space','private_private_space')),
  subtype         text,                           -- 축제·공연·전시·강좌·모집·지원금·팝업 등
  title           text not null,                  -- 원문 그대로
  start_date      date,
  end_date        date,
  time_text       text,                           -- 시간은 원문 표기
  place_id        text references place(id),
  place_text      text,
  spot_id         text references spot(id),
  organizer       text,
  target_text     text,                           -- 대상 요건: 요약하지 않은 원문 인용
  cost_text       text,
  apply_start     date,
  apply_end       date,
  apply_method    text,
  contact         text,                           -- 기관·부서명과 대표·부서 전화만
  verify_level    text not null check (verify_level in ('confirmed','unconfirmed')),
  state           text not null default 'active'
                  check (state in ('active','changed','cancelled','expired','hidden')),
  mention_count   integer not null default 0,     -- 근거 언급 수
  caution         text,                           -- 주의 문구
  poster_path     text,
  poster_status   text not null default 'missing'
                  check (poster_status in ('shown','link_only','missing')),
  poster_source   text,
  kogl_type       text,
  interests       text[] not null default '{}',   -- 추천용 표지: 관심 분야
  time_slots      text[] not null default '{}',   -- 평일 낮·평일 저녁·주말
  target_ages     text[] not null default '{}',
  target_households text[] not null default '{}',
  unknown_fields  text[] not null default '{}',   -- "확인되지 않음"으로 표시할 필드 (값 없음과 구분)
  manual_checked_on date,                         -- 사람이 점검하는 채널에서 온 항목의 점검일
  last_verified_at timestamptz not null default now(),
  next_verify_at  timestamptz,
  from_backfill   boolean not null default false, -- 최초 구축에서 들어온 항목
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create unique index item_source_external_uq on item (source_id, external_id)
  where external_id is not null;
create index item_region_dates_idx on item (region_id, state, start_date, end_date);
create index item_place_idx on item (place_id);
create index item_apply_end_idx on item (apply_end);

create table mention (
  id              uuid primary key default gen_random_uuid(),
  channel         text not null,                  -- web_search, press_feed, user_report, instagram_hashtag, x ...
  url             text,
  written_at      timestamptz,
  author_hash     text,                           -- 작성 주체 식별값의 해시. 계정명은 저장하지 않는다
  body_hash       text not null,
  simhash         text,                           -- 유사도 지문
  event_date      date,
  place_text      text,
  is_press        boolean not null default false,
  candidate_id    uuid references candidate(id),
  item_id         uuid references item(id),
  cluster_no      integer,                        -- 독립 출처 묶음 번호
  exclude_reason  text,
  created_at      timestamptz not null default now(),
  unique (channel, url, body_hash)
);

create table item_link (
  id          uuid primary key default gen_random_uuid(),
  item_id     uuid not null references item(id),
  url         text not null,
  role        text not null check (role in ('latest','previous')),
  checked_at  timestamptz not null default now(),
  unique (item_id, url)
);

create table field_evidence (
  id          uuid primary key default gen_random_uuid(),
  item_id     uuid not null references item(id),
  field       text not null,
  value       text,
  raw_document_id uuid references raw_document(id),
  mention_id  uuid references mention(id),
  quote       text,                               -- 인용 구절 (원문에 글자 그대로 있어야 함)
  evidence_count integer not null default 1,
  method      text not null check (method in ('rule','model','human')),
  reviewer    text,
  created_at  timestamptz not null default now()
);

create table detail_line (
  id          uuid primary key default gen_random_uuid(),
  item_id     uuid not null references item(id),
  ord         integer not null,
  kind        text not null check (kind in ('content','cast','scale','intent')),
  sentence    text not null,
  quote       text,
  unique (item_id, ord)
);

create table status_log (
  id          uuid primary key default gen_random_uuid(),
  target_type text not null,                      -- item, candidate, source ...
  target_id   text not null,
  from_state  text,
  to_state    text not null,
  at          timestamptz not null default now(),
  basis       text,
  decided_by  text not null check (decided_by in ('rule','model','human')),
  old_values  jsonb
);

create table review_task (
  id          uuid primary key default gen_random_uuid(),
  kind        text not null check (kind in (
              'manual_check','image_review','merge_approval','spot_approval','naver_search',
              'trace_official','add_place','rally_check','report_recheck','organizer_request',
              'region_approval','cap_reached','blocked_host')),
  target_type text,
  target_id   text,
  title       text not null,
  due_on      date,
  status      text not null default 'open' check (status in ('open','done','skipped')),
  result      jsonb,
  minutes     integer,                            -- 걸린 시간(분)
  created_at  timestamptz not null default now(),
  done_at     timestamptz
);

create table llm_decision (
  id          uuid primary key default gen_random_uuid(),
  kind        text not null check (kind in ('same_event','independent','change')),
  input_hash  text not null,
  result      jsonb not null,
  model       text not null,
  at          timestamptz not null default now(),
  unique (kind, input_hash)                       -- 다시 실행해도 결과가 바뀌지 않게
);

create table fetch_log (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  source_id   text,
  url         text not null,
  status_code integer,
  run_env     text not null
);

create table usage_log (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  month       text not null,                      -- 'YYYY-MM' (한국 시간)
  channel     text not null check (channel in ('llm','search','x')),
  kind        text,                               -- 호출 종류
  count       integer not null default 1,
  tokens_in   integer,
  tokens_out  integer,
  est_usd     numeric not null default 0
);
create index usage_log_month_idx on usage_log (month, channel);

create table metric_daily (
  day         date not null,
  name        text not null,
  value       numeric not null,
  detail      jsonb,
  primary key (day, name)
);

-- ───────────────────────── 2. 사용자 테이블 ─────────────────────────

create table profile (
  user_id     uuid primary key references auth.users(id) on delete cascade,
  home_dong   text,
  work_dong   text,
  age_band    text,
  household   text,
  interests   text[] not null default '{}',
  time_slots  text[] not null default '{}',
  is_operator boolean not null default false,
  consent_at  timestamptz,                        -- 개인정보 수집·이용 동의 시각
  created_at  timestamptz not null default now()
);

create table user_spot (
  user_id     uuid not null references auth.users(id) on delete cascade,
  spot_id     text not null references spot(id),
  notify      boolean not null default true,
  created_at  timestamptz not null default now(),
  primary key (user_id, spot_id)
);

create table saved_item (
  user_id     uuid not null references auth.users(id) on delete cascade,
  item_id     uuid not null references item(id),
  created_at  timestamptz not null default now(),
  primary key (user_id, item_id)
);

create table push_subscription (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  endpoint    text not null unique,
  keys        jsonb not null,
  device      text,
  created_at  timestamptz not null default now()
);

create table notification (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  kind        text not null check (kind in ('digest','changed','cancelled','corrected')),
  body        jsonb not null,
  sent_at     timestamptz not null default now(),
  read_at     timestamptz
);

create table report (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid references auth.users(id) on delete set null,
  kind        text not null check (kind in ('missing_event','wrong_info')),
  item_id     uuid references item(id),
  url         text,
  photo_path  text,
  body        text,
  status      text not null default 'open' check (status in ('open','done','rejected')),
  created_at  timestamptz not null default now()
);

create table organizer_request (
  id          uuid primary key default gen_random_uuid(),
  item_id     uuid references item(id),
  kind        text not null check (kind in ('correction','official_url','takedown')),
  contact     text not null,
  body        text,
  status      text not null default 'open' check (status in ('open','done','rejected')),
  due_at      timestamptz not null default (now() + interval '24 hours'),
  created_at  timestamptz not null default now()
);

create table region_request (
  region_code text primary key,
  count       integer not null default 0
);

-- ───────────────────────── 3. 행 수준 보안 ─────────────────────────

alter table region            enable row level security;
alter table source            enable row level security;
alter table spot              enable row level security;
alter table place             enable row level security;
alter table raw_document      enable row level security;
alter table candidate         enable row level security;
alter table item              enable row level security;
alter table mention           enable row level security;
alter table item_link         enable row level security;
alter table field_evidence    enable row level security;
alter table detail_line       enable row level security;
alter table status_log        enable row level security;
alter table review_task       enable row level security;
alter table llm_decision      enable row level security;
alter table fetch_log         enable row level security;
alter table usage_log         enable row level security;
alter table metric_daily      enable row level security;
alter table profile           enable row level security;
alter table user_spot         enable row level security;
alter table saved_item        enable row level security;
alter table push_subscription enable row level security;
alter table notification      enable row level security;
alter table report            enable row level security;
alter table organizer_request enable row level security;
alter table region_request    enable row level security;

-- 공개 데이터: 누구나 읽기만. '내림(hidden)' 항목은 읽히지 않는다.
create policy region_read on region for select using (true);
create policy place_read  on place  for select using (true);
create policy spot_read   on spot   for select using (status = 'active');
create policy item_read   on item   for select using (state <> 'hidden');
create policy item_link_read on item_link for select
  using (exists (select 1 from item i where i.id = item_link.item_id and i.state <> 'hidden'));
create policy detail_line_read on detail_line for select
  using (exists (select 1 from item i where i.id = detail_line.item_id and i.state <> 'hidden'));
-- 지표는 화면에 공개한다 (docs/05 11장).
create policy metric_read on metric_daily for select using (true);

-- 사용자 데이터: 본인만 읽고 쓴다.
create policy profile_own on profile for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid() and is_operator = false);
create policy user_spot_own on user_spot for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy saved_item_own on saved_item for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy push_subscription_own on push_subscription for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy notification_own_read on notification for select to authenticated
  using (user_id = auth.uid());
create policy notification_own_update on notification for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

-- 제보·신고·주최 측 요청: 누구나 접수만 할 수 있고, 읽기는 서비스 키로만.
create policy report_insert on report for insert to anon, authenticated
  with check (status = 'open' and (user_id is null or user_id = auth.uid()));
create policy organizer_request_insert on organizer_request for insert to anon, authenticated
  with check (status = 'open');

-- 그 밖의 테이블(source, raw_document, mention, candidate, field_evidence, status_log,
-- review_task, llm_decision, fetch_log, usage_log, region_request)은 정책을 두지 않는다.
-- 서비스 키로만 접근된다.
